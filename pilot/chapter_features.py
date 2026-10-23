from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import Field
from sqlalchemy import JSON, Column, MetaData, String, Table, delete, insert, select

from .corpus import PilotError
from .schemas import ErrorOut, StrictModel


MCP_TOOLS = []
metadata = MetaData()
graphs = Table("prerequisite_graph", metadata, Column("id", String(32), primary_key=True),
               Column("record", JSON, nullable=False))
SOURCE = Path(__file__).resolve().parents[1] / "data/prerequisites.json"


class Edge(StrictModel):
    source: str
    target: str
    reason: str = Field(min_length=1, max_length=300)


class Relations(StrictModel):
    schema_version: Literal[1] = Field(alias="schema")
    revision: int = Field(strict=True, ge=1)
    review_status: Literal["author-draft"]
    authorship: str
    edges: list[Edge] = Field(max_length=64)


class Node(StrictModel):
    id: str
    title: str
    source_sha256: str
    objective_ids: list[str]


class GraphOut(StrictModel):
    nodes: list[Node]
    edges: list[Edge]
    graph_sha256: str
    corpus_sha256: str
    revision: int
    review_status: Literal["author-draft"]
    authorship: str


class PlanIn(StrictModel):
    target: str = Field(min_length=1, max_length=80)
    max_nodes: int = Field(default=6, strict=True, ge=1, le=12)
    scenario: Literal["base", "cycle", "missing-node"] = "base"


class PlanOut(StrictModel):
    status: Literal["completed", "failed"]
    reason_code: str
    target: str
    ordered_lessons: list[Node]
    admitted_nodes: list[str]
    direct_lookup: list[Node]
    graph_added_ids: list[str]
    graph_sha256: str
    max_nodes: int
    relation_count: int
    limitations: list[str]


class Empty(StrictModel):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def validate_graph(nodes, edges):
    identifiers = {node["id"] for node in nodes}
    if any(edge["source"] not in identifiers or edge["target"] not in identifiers for edge in edges):
        return "GRAPH_MISSING_NODE"
    if len({(edge["source"], edge["target"]) for edge in edges}) != len(edges):
        return "GRAPH_DUPLICATE_EDGE"
    children = {identifier: [] for identifier in identifiers}
    for edge in edges:
        children[edge["source"]].append(edge["target"])
    active, done = set(), set()

    def visit(identifier):
        if identifier in active:
            return False
        if identifier in done:
            return True
        active.add(identifier)
        if not all(visit(child) for child in children[identifier]):
            return False
        active.remove(identifier)
        done.add(identifier)
        return True

    return None if all(visit(identifier) for identifier in sorted(identifiers)) else "GRAPH_CYCLE"


def bundled(store):
    try:
        raw = SOURCE.read_text(encoding="utf-8")
        if len(raw) > 20000:
            raise PilotError("GRAPH_INPUT_LIMIT")
        relations = Relations.model_validate_json(raw).model_dump()
    except OSError as exc:
        raise PilotError("GRAPH_SOURCE_UNAVAILABLE") from exc
    except ValueError as exc:
        raise PilotError("GRAPH_SOURCE_INVALID") from exc
    snapshot = store.snapshot()
    nodes = [{"id": d["id"], "title": d["title"], "source_sha256": d["source_sha256"],
              "objective_ids": d["objective_ids"]}
             for d in snapshot["documents"] if d["kind"] == "lesson"]
    if len(nodes) > 12 or validate_graph(nodes, relations["edges"]):
        raise PilotError("GRAPH_SOURCE_INVALID")
    content = {"nodes": nodes, "edges": relations["edges"],
               "corpus_sha256": snapshot["metadata"]["corpus_sha256"],
               **{key: relations[key] for key in ("revision", "review_status", "authorship")}}
    return GraphOut(**content, graph_sha256=digest(content)).model_dump()


def ingest(store):
    record = bundled(store)
    metadata.create_all(store.engine)
    with store.engine.begin() as connection:
        connection.execute(delete(graphs))
        connection.execute(insert(graphs).values(id="current", record=record))
    return record


def initialize(store):
    ingest(store)


def load(store):
    expected = bundled(store)
    with store.engine.connect() as connection:
        record = connection.execute(select(graphs.c.record).where(graphs.c.id == "current")).scalar_one_or_none()
    if record != expected:
        raise PilotError("GRAPH_STALE_OR_CORRUPT")
    return expected


def plan(graph, request):
    working = deepcopy(graph)
    if request.scenario == "cycle":
        working["edges"].append({"source": "access-control-lists", "target": "ipv4-subnetting",
                                 "reason": "Intentionally invalid cycle fixture; never persisted"})
    elif request.scenario == "missing-node":
        working["edges"].append({"source": "missing-lesson", "target": request.target,
                                 "reason": "Intentionally dangling fixture; never persisted"})
    nodes = {node["id"]: node for node in working["nodes"]}
    reason = validate_graph(working["nodes"], working["edges"])
    admitted, ordered = [], []
    if reason is None and request.target not in nodes:
        reason = "UNKNOWN_CONCEPT"
    if reason is None:
        parents = {identifier: [] for identifier in nodes}
        for edge in working["edges"]:
            parents[edge["target"]].append(edge["source"])

        def visit(identifier):
            if identifier in admitted:
                return True
            if len(admitted) >= request.max_nodes:
                return False
            admitted.append(identifier)
            if not all(visit(parent) for parent in sorted(parents[identifier])):
                return False
            ordered.append(nodes[identifier])
            return True

        if not visit(request.target):
            reason = "NODE_BUDGET_EXHAUSTED"
    completed = reason is None
    return {
        "status": "completed" if completed else "failed", "reason_code": reason or "PREREQUISITES_ORDERED",
        "target": request.target, "ordered_lessons": ordered, "admitted_nodes": admitted,
        "direct_lookup": [nodes[request.target]] if request.target in nodes else [],
        "graph_added_ids": [row["id"] for row in ordered if row["id"] != request.target],
        "graph_sha256": graph["graph_sha256"], "max_nodes": request.max_nodes,
        "relation_count": len(working["edges"]),
        "limitations": [
            "Original draft teaching relations, not official Cisco prerequisites or a protocol dependency proof.",
            "Direct lookup retrieves the requested source. Graph traversal adds the authored prerequisite chain.",
            "A failed plan may retain partial work; it is not a complete recommended learning path.",
            "No effectiveness, latency, LLM superiority or certification-pass claim."]}


def register(app, database, compare_handler, feature_tools):
    errors = {503: {"model": ErrorOut}}

    @app.get("/graph", response_model=GraphOut, responses=errors)
    def graph():
        return load(database())

    @app.post("/graph/ingest", response_model=GraphOut, responses=errors)
    def reingest(request: Empty):
        return ingest(database())

    @app.post("/graph/plan", response_model=PlanOut, responses=errors)
    def learning_path(request: PlanIn):
        """Compare lookup with a bounded prerequisite traversal; controlled bad fixtures never persist."""
        return plan(load(database()), request)
