"""Bounded extractive RAG: original draft previews, never fabricated approval."""

from collections import Counter
import math
import re
from typing import Literal

from langchain_core.documents import Document as LangDocument
from langchain_core.runnables import RunnableLambda
from pydantic import Field
from sqlalchemy import JSON, Column, MetaData, String, Table, delete, insert, select

from .corpus import PilotError
from .schemas import StrictModel
from .store import default_store


metadata = MetaData()
chunks = Table("retrieval_chunks", metadata, Column("id", String(80), primary_key=True),
               Column("record", JSON, nullable=False))
FACTS = [
    ("What is a VLAN?", "network-access-vlans", "A VLAN is a logical Layer 2 broadcast domain."),
    ("How many bits does an IPv4 address have?", "ipv4-subnetting",
     "An IPv4 address has 32 bits."),
    ("How does a router choose a matching route?", "routing-decisions",
     "For ordinary destination-based IP forwarding, the router selects the matching\n"
     "installed route with the longest prefix."),
    ("What can DHCP supply?", "dhcp-and-dns",
     "DHCP can supply a host with an address lease and other network settings."),
    ("How does an ordered IPv4 ACL decide?", "access-control-lists",
     "An ordinary ordered IPv4 access control list evaluates entries in order until\n"
     "the first matching entry determines the permit or deny decision."),
    ("Is JSON an authorization mechanism?", "rest-and-json",
     "JSON is one possible representation format,\nnot an authorization mechanism "
     "or a guarantee that an API follows REST."),
]
STOP = frozenset("a an the what how does do is are can of to in with and for have many".split())


class Chunk(StrictModel):
    id: str
    document_id: str
    title: str
    text: str
    start: int
    end: int
    source_sha256: str
    corpus_sha256: str
    review_status: Literal["author-draft"]


class Hit(Chunk):
    score: float = Field(ge=0, le=1.000001)


class SearchEnvelope(StrictModel):
    hits: list[Hit] = Field(max_length=12)


class ChunkList(StrictModel):
    chunks: list[Chunk]
    questions: list[str]
    method: Literal["bounded-lexical-cosine-no-embeddings"]


class QueryIn(StrictModel):
    question: str = Field(min_length=1, max_length=240)
    allow_draft_preview: bool = Field(default=False, strict=True)
    top_k: int = Field(default=8, ge=1, le=12, strict=True)
    scenario: Literal["base", "missing-source"] = "base"


class Evidence(StrictModel):
    document_id: str
    quote: str
    start: int
    end: int
    source_sha256: str


class AnswerOut(StrictModel):
    status: Literal["completed", "abstained"]
    reason_code: str
    answer: str | None
    citation: Evidence | None
    hits: list[Hit]
    stages: list[str]
    model: Literal["deterministic-extractive"]
    source_status: Literal["author-draft-preview-not-independent-approval"]


def tokenize(text):
    return Counter(word for word in re.findall(r"[a-z0-9]+", text.casefold()) if word not in STOP)


def cosine(left, right):
    denominator = math.sqrt(sum(v * v for v in left.values()) * sum(v * v for v in right.values()))
    return sum(value * right[word] for word, value in left.items()) / denominator if denominator else 0


def make_chunks(snapshot):
    rows = []
    sources = {d["id"]: d for d in snapshot["documents"] if d["kind"] == "lesson"}
    for _, identifier, quote in FACTS:
        if identifier not in sources or quote not in sources[identifier]["text"]:
            raise PilotError("SUPPORTED_FACT_NOT_IN_SOURCE")
    for document in sources.values():
        text = document["text"]
        for match in re.finditer(r"\S[\s\S]*?(?=\n\s*\n|\Z)", text):
            start, end = match.span()
            while start < end:
                boundary = min(start + 600, end)
                if boundary < end:
                    split = text.rfind(" ", start + 300, boundary)
                    if split != -1:
                        boundary = split
                rows.append(Chunk(
                    id=f"{document['id']}:{start}", document_id=document["id"],
                    title=document["title"], text=text[start:boundary], start=start, end=boundary,
                    source_sha256=document["source_sha256"],
                    corpus_sha256=snapshot["metadata"]["corpus_sha256"],
                    review_status=document["review_status"]).model_dump())
                start = boundary
    if not 1 <= len(rows) <= 512:
        raise PilotError("INDEX_CHUNK_LIMIT")
    return rows


def ingest(store):
    rows = make_chunks(store.snapshot())
    metadata.create_all(store.engine)
    with store.engine.begin() as connection:
        connection.execute(delete(chunks))
        connection.execute(insert(chunks), [{"id": row["id"], "record": row} for row in rows])
    return {"chunks": rows, "questions": [q for q, _, _ in FACTS],
            "method": "bounded-lexical-cosine-no-embeddings"}


def inspect(store):
    snapshot = store.snapshot()
    sources = {d["id"]: d for d in snapshot["documents"]}
    with store.engine.connect() as connection:
        stored = connection.execute(select(chunks.c.record).order_by(chunks.c.id)).scalars().all()
    if len(stored) > 512:
        raise PilotError("INDEX_CHUNK_LIMIT")
    rows = []
    for record in stored:
        try:
            chunk = Chunk.model_validate(record)
        except ValueError as exc:
            raise PilotError("INDEX_INVALID") from exc
        document = sources.get(chunk.document_id)
        if (document is None or chunk.corpus_sha256 != snapshot["metadata"]["corpus_sha256"]
                or chunk.source_sha256 != document["source_sha256"]
                or not 0 <= chunk.start < chunk.end <= len(document["text"])
                or document["text"][chunk.start:chunk.end] != chunk.text):
            raise PilotError("INDEX_STALE_OR_CORRUPT")
        rows.append(chunk)
    return rows


def search(store, query, limit, exclude_document=None):
    query_tokens = tokenize(query)
    scored = []
    for chunk in inspect(store):
        if chunk.document_id == exclude_document:
            continue
        document = LangDocument(page_content=chunk.text, metadata=chunk.model_dump(exclude={"text"}))
        score = cosine(query_tokens, tokenize(document.page_content))
        if score > 0:
            scored.append(Hit(**chunk.model_dump(), score=score))
    return sorted(scored, key=lambda row: (-row.score, row.id))[:limit]


async def search_chunks(query: str, limit: int = 8, exclude_document: str | None = None,
                        scenario: str = "base") -> dict:
    """Return bounded original-draft chunks, preserving exact source identity."""
    if scenario != "base" or not 1 <= limit <= 12 or not 1 <= len(query) <= 240:
        raise PilotError("INVALID_RETRIEVAL_INPUT")
    if exclude_document is not None and exclude_document not in {row[1] for row in FACTS}:
        raise PilotError("INVALID_RETRIEVAL_INPUT")
    return {"hits": [row.model_dump() for row in search(
        default_store(), query, limit, exclude_document)]}


def normal(question):
    return " ".join(question.casefold().strip().rstrip("?").split())


async def answer(store, tools, request):
    snapshot = store.snapshot()
    sources = {d["id"]: d for d in snapshot["documents"]}

    async def retrieve(value):
        if not value.allow_draft_preview:
            return {"request": value, "hits": [], "reason": "DRAFT_PREVIEW_APPROVAL_REQUIRED",
                    "stages": ["draft-preview-admission"]}
        try:
            excluded = next((row[1] for row in FACTS if normal(row[0]) == normal(value.question)), None
                            ) if value.scenario == "missing-source" else None
            envelope = SearchEnvelope.model_validate(await tools.call(
                "search_chunks", {"query": value.question, "limit": value.top_k,
                                  "exclude_document": excluded}))
        except ValueError as exc:
            raise PilotError("TOOL_OUTPUT_INVALID") from exc
        if len(envelope.hits) > value.top_k:
            raise PilotError("TOOL_OUTPUT_INVALID")
        for hit in envelope.hits:
            source = sources.get(hit.document_id)
            if (source is None or source["source_sha256"] != hit.source_sha256
                    or source["kind"] != "lesson" or source["title"] != hit.title
                    or hit.id != f"{hit.document_id}:{hit.start}"
                    or hit.corpus_sha256 != snapshot["metadata"]["corpus_sha256"]
                    or not 0 <= hit.start < hit.end <= len(source["text"])
                    or source["text"][hit.start:hit.end] != hit.text):
                raise PilotError("TOOL_EVIDENCE_INVALID")
        return {"request": value, "hits": envelope.hits, "reason": "INSUFFICIENT_EVIDENCE",
                "stages": ["draft-preview-admission", "native-mcp-retrieval"]}

    def extract(state):
        state["answer"], state["citation"] = None, None
        if not state["request"].allow_draft_preview:
            return state
        fact = next((row for row in FACTS if normal(row[0]) == normal(state["request"].question)), None)
        if fact is None:
            state["reason"] = "UNSUPPORTED_TASK"
        else:
            _, identifier, quote = fact
            hit = next((hit for hit in state["hits"]
                        if hit.document_id == identifier and quote in hit.text), None)
            if hit is not None:
                start = hit.start + hit.text.index(quote)
                state["answer"] = quote
                state["citation"] = Evidence(
                    document_id=identifier, quote=quote, start=start, end=start + len(quote),
                    source_sha256=hit.source_sha256)
                state["reason"] = "SUPPORTED_EXACT_SPAN"
        state["stages"].append("supported-span-selection")
        return state

    def verify(state):
        citation = state["citation"]
        if citation is not None:
            source = sources[citation.document_id]
            if source["text"][citation.start:citation.end] != state["answer"]:
                raise PilotError("EVIDENCE_INVALID")
        state["stages"].append("exact-source-validation")
        return AnswerOut(
            status="completed" if citation else "abstained", reason_code=state["reason"],
            answer=state["answer"], citation=citation, hits=state["hits"], stages=state["stages"],
            model="deterministic-extractive",
            source_status="author-draft-preview-not-independent-approval")

    pipeline = RunnableLambda(retrieve) | RunnableLambda(extract) | RunnableLambda(verify)
    return await pipeline.ainvoke(request)
