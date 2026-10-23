import asyncio
from copy import deepcopy
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select, update

from pilot.api import create_app
from pilot.chapter import SPEC
from pilot.chapter_features import initialize
from pilot.core import compare
from pilot.corpus import PilotError
from pilot.store import Store


class IndexTools:
    def __init__(self, store):
        self.store, self.calls, self.corrupt = store, 0, False

    async def call(self, name, arguments):
        from pilot.retrieval import search
        assert name == "search_chunks"
        self.calls += 1
        hits = [row.model_dump() for row in search(
            self.store, arguments["query"], arguments["limit"], arguments.get("exclude_document"))]
        if self.corrupt and hits:
            hits[0]["text"] += " forged"
        return {"hits": hits}


@pytest.fixture
def lab(tmp_path):
    store = Store("sqlite:///" + str(tmp_path / "next.sqlite"))
    store.seed()
    initialize(store)
    tools = IndexTools(store)
    async def local(request):
        return await compare(**request.model_dump())
    with TestClient(create_app(store, local, tools)) as client:
        yield client, tools, store
    store.engine.dispose()


def test_identity_questions_and_concepts(lab):
    client, _, _ = lab
    assert client.get("/chapter").json()["number"] == SPEC.number
    learning = client.get("/knowledge").json()
    assert len(learning["questions"]) == 7 and learning["sections"][-1]["id"] == "understanding"
    assert "correct" not in learning["questions"][0]
    assert len({row["question"] for row in learning["questions"]}) == 7
    result = client.post("/understanding", json={"answers": [q.correct for q in SPEC.questions]})
    assert result.json()["score"] == 7


def credential(client, name):
    result = client.post("/learners", json={"display_name": name})
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["token"]}


@pytest.mark.skipif(SPEC.number != 7, reason="Memory capability")
def test_approval_scope_expiry_and_reset(lab, monkeypatch):
    from pilot import chapter_features as feature
    client, _, _ = lab
    clock = int(time.time())
    monkeypatch.setattr(feature, "now", lambda: clock)
    alice, bob = credential(client, "Maya"), credential(client, "Jamal")
    payload = {"topic_id": "ipv4-subnetting", "note": "Practise /26", "approved": True,
               "ttl_seconds": 5}
    assert client.post("/memory", headers=alice, json={**payload, "approved": False}).status_code == 422
    assert client.post("/memory", headers=alice, json={**payload, "approved": 1}).status_code == 422
    assert client.post("/memory", headers=alice, json={**payload, "learner_id": "forged"}).status_code == 422
    assert client.get("/memory").status_code == 401
    result = client.post("/memory", headers=alice, json=payload)
    assert result.status_code == 200
    identifier = result.json()["id"]
    assert client.get(f"/memory/{identifier}", headers=bob).status_code == 404
    assert client.delete(f"/memory/{identifier}", headers=bob).status_code == 404
    assert client.get("/memory", headers={**bob, "X-Learner-ID": "Maya"}).json()["memories"] == []
    assert len(client.get("/recommendations", headers=alice).json()["recommendations"]) == 1
    clock += 6
    assert client.get("/memory", headers=alice).json()["memories"][0]["status"] == "expired"
    assert not client.get("/recommendations", headers=alice).json()["recommendations"]
    assert client.delete("/memory", headers=alice).json()["deleted"] == 1
    assert client.get("/memory", headers=alice).json()["memories"] == []


@pytest.mark.skipif(SPEC.number != 7, reason="Memory capability")
def test_memory_conflict_forged_owner_and_token_digest(lab):
    from pilot.chapter_features import learners
    client, _, store = lab
    auth = credential(client, "Maya")
    payload = {"topic_id": "network-access-vlans", "note": "Review VLAN domains", "approved": True}
    row = client.post("/memory", headers=auth, json=payload).json()
    assert client.post("/memory", headers=auth, json=payload).status_code == 409
    path = "/memory/" + row["id"]
    updated = client.put(path, headers=auth, json={**payload, "expected_revision": 1})
    assert updated.json()["revision"] == 2
    assert client.put(path, headers=auth, json={**payload, "expected_revision": 1}).status_code == 409
    assert client.get("/memory", headers={"Authorization": "Bearer forged"}).status_code == 401
    with store.engine.connect() as connection:
        digest = connection.execute(select(learners.c.token_sha256)).scalar_one()
    assert auth["Authorization"].removeprefix("Bearer ") not in digest and len(digest) == 64
    assert client.delete(path, headers=auth).json()["deleted"] == 1
    assert not client.get("/recommendations", headers=auth).json()["recommendations"]


@pytest.mark.skipif(SPEC.number != 8, reason="Retrieval capability")
def test_draft_admission_all_domains_exact_spans_and_missing_source(lab):
    from pilot.retrieval import FACTS
    client, tools, store = lab
    result = client.post("/retrieval/answer", json={"question": "What is a VLAN?"})
    assert result.json()["reason_code"] == "DRAFT_PREVIEW_APPROVAL_REQUIRED" and tools.calls == 0
    sources = {d["id"]: d for d in store.snapshot()["documents"]}
    for question, document_id, quote in FACTS:
        result = client.post("/retrieval/answer", json={
            "question": question, "allow_draft_preview": True, "top_k": 12})
        assert result.status_code == 200
        body = result.json()
        assert body["status"] == "completed", (question, body["reason_code"])
        assert body["answer"] == quote
        citation = body["citation"]
        assert sources[document_id]["text"][citation["start"]:citation["end"]] == quote
        assert "native-mcp-retrieval" in body["stages"]
    missing = client.post("/retrieval/answer", json={
        "question": "What is a VLAN?", "allow_draft_preview": True, "scenario": "missing-source"}).json()
    assert missing["status"] == "abstained" and missing["citation"] is None
    assert all(hit["document_id"] != "network-access-vlans" for hit in missing["hits"])
    unknown = client.post("/retrieval/answer", json={
        "question": "Give me tomorrow's exam questions", "allow_draft_preview": True}).json()
    assert unknown["reason_code"] == "UNSUPPORTED_TASK"


@pytest.mark.skipif(SPEC.number != 8, reason="Retrieval capability")
def test_corrupt_index_or_tool_and_atomic_reingest(lab):
    from pilot.retrieval import chunks, inspect
    client, tools, store = lab
    assert len(inspect(store)) > 6
    tools.corrupt = True
    response = client.post("/retrieval/answer", json={
        "question": "What is a VLAN?", "allow_draft_preview": True})
    assert response.status_code == 503 and response.json()["detail"] == "TOOL_EVIDENCE_INVALID"
    tools.corrupt = False
    with store.engine.begin() as connection:
        record = connection.execute(select(chunks.c.record).limit(1)).scalar_one()
        record["text"] += "tampered"
        connection.execute(update(chunks).where(chunks.c.id == record["id"]).values(record=record))
    assert client.get("/retrieval/chunks").status_code == 503
    assert client.post("/retrieval/ingest", json={}).status_code == 200
    assert client.get("/retrieval/chunks").status_code == 200
    for payload in [{"top_k": 0}, {"top_k": True}, {"allow_draft_preview": 1}, {"extra": "bad"}]:
        assert client.post("/retrieval/answer", json={"question": "What is a VLAN?", **payload}).status_code == 422


@pytest.mark.skipif(SPEC.number != 9, reason="Graph capability")
def test_graph_order_cycle_missing_and_budget(lab):
    client, _, _ = lab
    graph = client.get("/graph").json()
    result = client.post("/graph/plan", json={"target": "access-control-lists"}).json()
    assert result["status"] == "completed"
    order = [row["id"] for row in result["ordered_lessons"]]
    assert order[-1] == "access-control-lists"
    assert order.index("ipv4-subnetting") < order.index("routing-decisions")
    assert order.index("network-access-vlans") < order.index("routing-decisions")
    assert len(result["direct_lookup"]) == 1 and len(result["graph_added_ids"]) == 3
    for scenario, code in [("cycle", "GRAPH_CYCLE"), ("missing-node", "GRAPH_MISSING_NODE")]:
        body = client.post("/graph/plan", json={
            "target": "access-control-lists", "scenario": scenario}).json()
        assert body["status"] == "failed" and body["reason_code"] == code
        assert client.get("/graph").json() == graph
    result = client.post("/graph/plan", json={"target": "access-control-lists", "max_nodes": 1}).json()
    assert result["reason_code"] == "NODE_BUDGET_EXHAUSTED"
    assert len(result["admitted_nodes"]) == 1
    assert client.post("/graph/plan", json={"target": "not-a-lesson"}).json()["reason_code"] == "UNKNOWN_CONCEPT"


@pytest.mark.skipif(SPEC.number != 9, reason="Graph capability")
def test_corrupt_graph_fails_and_reingest_repairs(lab):
    from pilot.chapter_features import graphs
    client, _, store = lab
    with store.engine.begin() as connection:
        record = connection.execute(select(graphs.c.record)).scalar_one()
        record["edges"][0]["source"] = "missing"
        connection.execute(update(graphs).values(record=record))
    assert client.get("/graph").status_code == 503
    assert client.post("/graph/ingest", json={}).status_code == 200
    assert client.get("/graph").status_code == 200
