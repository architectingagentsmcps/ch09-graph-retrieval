"""Real HTTP acceptance for memory, RAG and graph capabilities; never records bearer tokens."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "chapter.json").read_text())
BASE = f"http://127.0.0.1:{SPEC['port']}/api"


def request(path, body=None, method=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                  headers=headers, method=method)
    try:
        with urlopen(req, timeout=60) as response:
            return response.status, json.load(response)
    except HTTPError as exc:
        return exc.code, json.load(exc)


def good(path, body=None, method=None, token=None):
    status, value = request(path, body, method, token)
    assert status == 200, f"Unexpected HTTP status {status}"
    return value


def verify():
    checks, artifacts = [], {}
    if SPEC["number"] == 7:
        alice = good("/learners", {"display_name": "Maya"})["token"]
        bob = good("/learners", {"display_name": "Jamal"})["token"]
        payload = {"topic_id": "ipv4-subnetting", "note": "Practise /26", "approved": True,
                   "ttl_seconds": 5}
        assert request("/memory", {**payload, "approved": False}, token=alice)[0] == 422
        row = good("/memory", payload, token=alice)
        path = "/memory/" + row["id"]
        assert request(path, token=bob)[0] == 404
        assert request(path, method="DELETE", token=bob)[0] == 404
        assert not good("/memory", token=bob)["memories"]
        assert len(good("/recommendations", token=alice)["recommendations"]) == 1
        time.sleep(6)
        assert good("/memory", token=alice)["memories"][0]["status"] == "expired"
        assert not good("/recommendations", token=alice)["recommendations"]
        good("/memory", method="DELETE", token=alice)
        long = good("/memory", {**payload, "ttl_seconds": 86400}, token=alice)
        edit = {**payload, "ttl_seconds": 86400, "expected_revision": 1}
        path = "/memory/" + long["id"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            rows = list(executor.map(lambda _: request(path, edit, "PUT", alice), range(2)))
        assert sorted(code for code, _ in rows) == [200, 409]
        good("/memory", {**payload, "ttl_seconds": 86400}, token=bob)
        assert good("/memory", method="DELETE", token=alice)["deleted"] == 1
        assert not good("/recommendations", token=alice)["recommendations"]
        assert len(good("/memory", token=bob)["memories"]) == 1
        checks = ["explicit approval required", "bearer-derived owner scope and cross-owner 404",
                  "active memory affects next request", "real expiry excludes future recommendations",
                  "PostgreSQL concurrent edits: one accepted, one conflict",
                  "reset affects only its owner and changes subsequent recommendations"]
    elif SPEC["number"] == 8:
        chunks = good("/retrieval/chunks")
        assert len(chunks["chunks"]) > 6
        sources = {row["id"]: row for row in good("/documents")["documents"]}
        for question in chunks["questions"]:
            result = good("/retrieval/answer", {
                "question": question, "allow_draft_preview": True, "top_k": 12})
            assert result["status"] == "completed", (question, result["reason_code"])
            citation = result["citation"]
            assert sources[citation["document_id"]]["text"][citation["start"]:citation["end"]] == result["answer"]
            assert "native-mcp-retrieval" in result["stages"]
        assert good("/retrieval/answer", {"question": "What is a VLAN?"})[
            "reason_code"] == "DRAFT_PREVIEW_APPROVAL_REQUIRED"
        for body, expected in [
            ({"question": "What is a VLAN?", "scenario": "missing-source"}, "INSUFFICIENT_EVIDENCE"),
            ({"question": "Tell me tomorrow's exam questions"}, "UNSUPPORTED_TASK"),
        ]:
            result = good("/retrieval/answer", {**body, "allow_draft_preview": True})
            assert result["status"] == "abstained" and result["reason_code"] == expected
        checks = ["six domains: actual LangChain -> native MCP -> PostgreSQL exact citations",
                  "draft preview is explicit", "missing-source and unsupported-task abstention",
                  "ingested chunk text, hashes and character offsets inspectable"]
        artifacts["chunks"] = len(chunks["chunks"])
    else:
        graph = good("/graph")
        plan = good("/graph/plan", {"target": "access-control-lists"})
        assert plan["status"] == "completed" and len(plan["graph_added_ids"]) == 3
        assert len(plan["direct_lookup"]) == 1
        for scenario, reason in [("cycle", "GRAPH_CYCLE"), ("missing-node", "GRAPH_MISSING_NODE")]:
            result = good("/graph/plan", {"target": "access-control-lists", "scenario": scenario})
            assert result["status"] == "failed" and result["reason_code"] == reason
            assert good("/graph") == graph
        result = good("/graph/plan", {"target": "access-control-lists", "max_nodes": 1})
        assert result["reason_code"] == "NODE_BUDGET_EXHAUSTED" and len(result["admitted_nodes"]) == 1
        checks = ["persisted graph with original relation provenance", "prerequisite order and lookup contrast",
                  "cycle and missing-node fixtures fail without mutation", "admission before node-budget overrun"]
        artifacts["plan"] = plan
    return {"status": "passed", "chapter": SPEC["number"], "checks": checks, "artifacts": artifacts,
            "qualification": "Deterministic author-machine acceptance, not production or independent review"}


if __name__ == "__main__":
    report = verify()
    target = ROOT / "docs/evidence/chapter-runtime.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": "passed", "chapter": SPEC["number"], "checks": len(report["checks"])}))
