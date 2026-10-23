# CCNA Study Coach — Chapter 9: Follow the Prerequisites

Explore an original prerequisite graph, compare direct lookup and traverse with explicit failure bounds.

Independent Python/React/PostgreSQL Docker Compose project. It contains its own
complete source, locks and original starter corpus; no neighboring repository is
needed at runtime. The distinct **Chapter lab** is added to the common bounded
agent comparison, source inspection, Swagger and Knowledge Base.

## Run a fresh clone

```bash
cp .env.example .env
# Set a fresh POSTGRES_PASSWORD; do not commit .env.
docker compose up --build -d
docker compose ps
```

Open <http://127.0.0.1:8288> → **Chapter lab**.
Swagger: <http://127.0.0.1:8288/api/docs>.
The **APIs** screen lists actual OpenAPI operations and their response contracts.

The study agent and course MCP server are separate modules and containers.
Only the UI is host-published. PostgreSQL, API, MCP and agent ports are private.
The seed container successfully exits after transactional ingestion. Its shared
Python image has one build owner, avoiding conflicting image exports.
Use `UI_PORT` or `PILOT_SUBNET` to resolve host conflicts, never prune other projects.

Existing rehearsal volumes require their original retained private environment
file: `docker compose --env-file /path/to/private/ccna-ch9.env up -d`.
A new password does not automatically change an existing PostgreSQL role.
`docker compose stop` preserves data. Deleting volumes destroys retained state.

## Practical learning sequence

1. Read **About this Project → Concept Preview** and flip the specific concept cards.
2. Run the normal chapter lab.
3. Change one boundary: refuse consent/expire a memory; omit draft approval or
   remove evidence; inject a graph cycle or reduce the node allowance.
4. Inspect the real source, result, provenance and explicit failure.
5. Explain the design before answering the seven original self-check questions.

See [chapter workshop and ADR](docs/next-workshop.md).
**Check My Understanding** remains last; abbreviations are collapsed by default.

## Exact scope

- **Chapter 7:** server-issued random local bearer capabilities, hashed at rest;
  explicit approval, owner-filtered memory, revision conflicts, expiry and reset.
  These are fictional local profiles, not production login or verified identity.
  Do not enter real personal data. Credentials stay in tab-scoped storage, not URLs
  or screenshots. They expire after 31 days; closing the tab may lose access.
  Memory expiry ends recommendation use, not physical storage: expired rows
  remain visible only to their owner until explicitly forgotten or reset.
- **Chapter 8:** actual LangChain Runnable pipeline, a native `search_chunks` MCP
  tool and exact source chunks in PostgreSQL. Lexical cosine is the explicit
  deterministic retrieval baseline, **not an embedding model or pgvector**.
  Six supported original questions span the six domain starters. A matched
  source quote is generated extractively; arbitrary unsupported tasks abstain.
  Independent review is pending, so draft preview must be explicitly approved.
- **Chapter 9:** persisted, original six-concept prerequisite graph, exact lesson
  provenance, bounded traversal, cycle/dangling-node detection and direct-lookup
  contrast. Draft teaching relations are not an official Cisco dependency map.

The shared Python image includes LangChain Core; only Chapter 8 actually invokes
its pipeline. No unused framework is presented as runtime orchestration.
The common comparison supports optional Azure proposals, deterministic by
default, with explicit provider errors and no silent fallback. These acceptance
rehearsals do not qualify live Azure. Memory and graph operations need no LLM.

## Verification

Use Python 3.12 and Node 22.12+; Docker pins the runtime versions.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock
.venv/bin/python -m pytest -q -p no:cacheprovider
cd frontend
npm ci
npm run build
cd ..
python3 scripts/verify_runtime.py
python3 scripts/verify_chapter.py
```

Browser checks: set `CHROME_PATH` to installed Chrome, then run
`npm run test:e2e` from `frontend/`. Evidence uses lowercase filenames in
`docs/evidence/`; chapter-specific desktop/mobile screenshots are in `screenshots/`.

The six original v1.1 lessons remain partial draft coverage, not every exam
objective or an exam-pass guarantee. No proprietary courseware or exam dumps.
Production identity, independent technical/learner review, multi-user deployment,
live-Azure, scale and release qualification remain open gates.

## Repository names and existing Docker data

Repository folders use `chNN-...` names. Run Docker Compose from this repository.
The explicit `name:` in `compose.yaml` intentionally stays unchanged when the
folder is renamed, preserving existing containers, networks and PostgreSQL
volumes. Keep the same private environment file and project name when reusing
data; a different `-p` selects a separate project and its resources.
