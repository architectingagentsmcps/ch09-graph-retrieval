# Run, change, explain — Chapters 7–9

## Chapter 7: memory with permission

Maya asks the coach to remember that she wants more subnet-boundary practice.
Create a fictional local learner, review the note and expiry, explicitly approve
the checkbox, and write memory. Make a **new recommendation request** to observe
the effect. Create Jamal: his list must not contain Maya's memory. Switching
learner does not authorize reading another learner's rows.

Try the five-second expiry, wait, then request recommendations again. The record
is visibly expired, but no longer contributes. Reset affects only the current
learner and changes the next request. A note is an approved preference, not a
medical/educational diagnosis or mastery score.
Expiry is recommendation-use expiry. Expired rows remain owner-visible for
inspection until forgetting/reset physically deletes them; no automatic
retention-purge or production privacy-compliance claim is made.

ADR: persist only explicitly approved preferences; derive ownership from a
server-validated unguessable capability; never trust a client learner-ID field.
Use SQL predicates for scope, source hashes for staleness, optimistic revisions
for edits, and current server time for expiry. Retain no hidden model-inferred
profile. This loopback capability demo does not replace later production IAM.

## Chapter 8: original evidence before an answer

```mermaid
flowchart LR
  Maya["Maya asks an original supported question"] --> Consent["Explicit draft-preview admission"]
  Consent --> Chain["Actual LangChain Runnable pipeline"]
  Chain --> MCP["Native search_chunks MCP tool"]
  MCP --> DB[("PostgreSQL exact source chunks")]
  DB --> Select["Supported-span selection"]
  Select --> Verify["Hash + offset + exact-source validation"]
  Verify --> Result["Quote with citation, or explicit abstention"]
```

First run without draft-preview approval: no retrieval call should be admitted.
Approve the teaching preview and ask the six sample questions. Inspect chunks,
source status, exact character offsets, current corpus hash and retrieved scores.
Remove the supporting source with the controlled fixture. An unrestricted new
question must abstain rather than getting a plausible uncited answer.

ADR: start with a bounded lexical cosine baseline over real PostgreSQL chunks.
LangChain actually composes retrieve/select/verify; MCP actually transports the
retrieval request. No embedding download, external model or vector extension is
needed to establish this teaching baseline. A score is not confidence or truth.
Source/index mismatches fail explicitly and require re-ingestion. Never silently
relabel author drafts as independently approved. Revisit vector/hybrid retrieval
only with a larger retained workload and measured benefit.

## Chapter 9: explain why a graph adds anything

```mermaid
flowchart LR
  IPv4["IPv4 boundaries"] --> Routing["Routing decisions"]
  VLAN["VLANs and broadcast domains"] --> Routing
  Routing --> ACL["IPv4 ACLs"]
  Services["DHCP and DNS"] --> REST["REST and JSON"]
```

Select ACLs. Direct lookup returns its lesson; graph traversal adds the IPv4,
VLAN and routing prerequisites in prerequisite-first order. Edge explanations
are original draft teaching choices, not Cisco-approved protocol dependencies.
Inject a cycle or missing node; it must fail visibly without changing the saved
base graph. Set the allowance to one: the partial trace is not a complete plan.

ADR: use a six-node adjacency list in PostgreSQL rather than a separate graph
database. Validate references and cycles before traversal; admit nodes before
visiting; preserve partial work on budget failure. Compare actual returned
sources, not invented scores or latency. Revisit a graph database only when the
relationship/query workload justifies it.

## Common boundaries and acceptance

One agent container and one native MCP-server container retain the common
comparison baseline. Memory and graph operations are ordinary deterministic
code; no hidden agent team or Temporal workflow is implied.
Pass the seven chapter-specific self-check questions only after explaining one
normal path and one failure. Author-machine tests and screenshots do not close
independent learner, production identity or full certification-coverage gates.
