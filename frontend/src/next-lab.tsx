import { useEffect, useState } from "react";
import { api, message, post } from "./http";

export interface Chapter {number: number; title: string; slug: string; goal: string; port: number}
interface Profile {id: string; display_name: string; token: string; expires_at: number}
interface Memory {id: string; topic_id: string; note: string; revision: number; expires_at: number; status: string}
interface Recommendation {topic_id: string; title: string; basis: string}
interface Chunk {id: string; document_id: string; text: string; start: number; end: number;
  title: string; source_sha256: string; corpus_sha256: string; review_status: string}
interface ChunkList {chunks: Chunk[]; questions: string[]; method: string}
interface Answer {status: string; reason_code: string; answer: string | null;
  citation: {document_id: string; quote: string; start: number; end: number; source_sha256: string} | null;
  hits: (Chunk & {score: number})[]; stages: string[]; model: string; source_status: string}
interface GraphNode {id: string; title: string; source_sha256: string; objective_ids: string[]}
interface Edge {source: string; target: string; reason: string}
interface Graph {nodes: GraphNode[]; edges: Edge[]; graph_sha256: string; corpus_sha256: string;
  review_status: string; authorship: string}
interface Plan {status: string; reason_code: string; ordered_lessons: GraphNode[];
  admitted_nodes: string[]; direct_lookup: GraphNode[]; graph_added_ids: string[]; limitations: string[]}
const storage = "ccna-ch07-local-capabilities-v1";
const labels: Record<string, string> = {"ipv4-subnetting": "IPv4 boundaries", "network-access-vlans": "VLANs",
  "routing-decisions": "Routing decisions", "dhcp-and-dns": "DHCP and DNS",
  "access-control-lists": "IPv4 ACLs", "rest-and-json": "REST and JSON"};
function profileValue(value: unknown): value is Profile {
  if (typeof value !== "object" || value === null) return false;
  return "id" in value && typeof value.id === "string" && /^[0-9a-f-]{36}$/i.test(value.id) &&
    "token" in value && typeof value.token === "string" && /^[A-Za-z0-9_-]{40,128}$/.test(value.token) &&
    "display_name" in value && typeof value.display_name === "string" &&
    "expires_at" in value && typeof value.expires_at === "number" && Number.isInteger(value.expires_at);
}
function Diagram({graph}: {graph: Graph}) {
  const positions: Record<string, [number, number]> = {"ipv4-subnetting": [25,25],
    "network-access-vlans": [25,160], "routing-decisions": [335,95],
    "access-control-lists": [645,95], "dhcp-and-dns": [25,305], "rest-and-json": [645,305]};
  return <><svg className="next-graph" viewBox="0 0 900 410" role="img"
    aria-label="Original learning graph: IPv4 and VLANs precede routing; routing precedes ACLs; DHCP and DNS precede REST.">
    <defs><marker id="graph-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">
      <path d="M0 0L10 5L0 10z" fill="#176b61"/></marker></defs>
    {graph.edges.map(edge => {const [x,y] = positions[edge.source], [a,b] = positions[edge.target];
      return <path key={`${edge.source}-${edge.target}`} d={`M${x+220} ${y+35}L${a-5} ${b+35}`}
        fill="none" stroke="#176b61" strokeWidth="3" markerEnd="url(#graph-arrow)"/>;})}
    {graph.nodes.map(node => {const [x,y] = positions[node.id]; return <g key={node.id}>
      <rect x={x} y={y} width="220" height="70" rx="17" fill="#edf3e8" stroke="#176b61" strokeWidth="2"/>
      <text x={x+110} y={y+42} textAnchor="middle" fontSize="19" fill="#183b3a">{labels[node.id]}</text></g>;})}
  </svg><div className="graph-text"><h3>Prerequisite → next concept</h3>
    <ul>{graph.edges.map(edge => <li key={`${edge.source}-${edge.target}`}>
      <strong>{labels[edge.source]} → {labels[edge.target]}</strong><p>{edge.reason}</p></li>)}</ul></div></>;
}

export function ChapterLab({chapter}: {chapter: Chapter}) {
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [profiles,setProfiles] = useState<Profile[]>([]);
  const [profile,setProfile] = useState<Profile | null>(null);
  const [name,setName] = useState("Maya");
  const [memories,setMemories] = useState<Memory[]>([]);
  const [recommendations,setRecommendations] = useState<Recommendation[]>([]);
  const [topic,setTopic] = useState("ipv4-subnetting");
  const [note,setNote] = useState("Practise finding /26 network boundaries");
  const [approved,setApproved] = useState(false);
  const [ttl,setTTL] = useState(86400);
  const [chunks,setChunks] = useState<ChunkList | null>(null);
  const [question,setQuestion] = useState("What is a VLAN?");
  const [allowDraft,setAllowDraft] = useState(false);
  const [limit,setLimit] = useState(8);
  const [scenario,setScenario] = useState("base");
  const [answer,setAnswer] = useState<Answer | null>(null);
  const [graph,setGraph] = useState<Graph | null>(null);
  const [target,setTarget] = useState("access-control-lists");
  const [budget,setBudget] = useState(6);
  const [plan,setPlan] = useState<Plan | null>(null);
  async function act(fn: () => Promise<void>) {
    setBusy(true); setError("");
    try { await fn(); } catch(e) {setError(message(e));} finally {setBusy(false);}
  }
  async function scoped<T>(p: Profile, path: string, options: RequestInit = {}) {
    const headers = new Headers(options.headers);
    headers.set("Authorization", `Bearer ${p.token}`);
    return api<T>(path, {...options, headers});
  }
  async function refresh(p: Profile) {
    const [m,r] = await Promise.all([
      scoped<{memories: Memory[]}>(p,"/memory"),
      scoped<{recommendations: Recommendation[]}>(p,"/recommendations")]);
    setMemories(m.memories); setRecommendations(r.recommendations);
  }
  useEffect(() => {
    void act(async () => {
      if (chapter.number === 7) {
        const raw = sessionStorage.getItem(storage);
        if (raw) {
          const values: unknown = JSON.parse(raw);
          if (!Array.isArray(values) || values.length > 10 || !values.every(profileValue))
            throw new Error("Stored local learner capabilities are invalid. Do not assume another learner's identity.");
          setProfiles(values);
          if (values.length) {setProfile(values[0]); await refresh(values[0]);}
        }
      } else if (chapter.number === 8) setChunks(await api<ChunkList>("/retrieval/chunks"));
      else setGraph(await api<Graph>("/graph"));
    });
  }, [chapter.number]);
  return <section aria-label="Chapter-specific laboratory">
    <span className="eyebrow">Chapter {chapter.number} / practical experiment</span>
    <h1>{chapter.title}</h1><p className="lead">{chapter.goal}</p>
    {error && <div className="error" role="alert">{error}</div>}
    {chapter.number === 7 && <>
      <div className="panel"><h2>A memory needs permission</h2>
        <p>Local bearer-capability demo, not production login. Use fictional names and no personal data.
          Credentials stay in this browser tab's storage and are never shown in book screenshots.</p>
        <div className="controls"><label>Fictional learner<input aria-label="Fictional learner" value={name}
          maxLength={40} onChange={e=>setName(e.target.value)}/></label>
          <button disabled={busy || profiles.length >= 10} onClick={()=>void act(async()=>{
            const p = await api<Profile>("/learners",post({display_name:name}));
            const next = [...profiles,p]; sessionStorage.setItem(storage,JSON.stringify(next));
            setProfiles(next); setProfile(p); await refresh(p);
          })}>Create local learner</button>
          {!!profiles.length && <label>Active learner<select aria-label="Active learner" value={profile?.id ?? ""}
            disabled={busy} onChange={e=>void act(async()=>{
              const selected = profiles.find(p=>p.id===e.target.value);
              if (!selected) throw new Error("Unknown local learner");
              setMemories([]);setRecommendations([]);setProfile(selected);await refresh(selected);
            })}>{profiles.map(p=><option key={p.id} value={p.id}>{p.display_name}</option>)}</select></label>}
        </div></div>
      {profile && <>
        <div className="panel"><h2>Approve a weak-topic preference</h2><p>Current learner: <strong>{profile.display_name}</strong></p>
          <div className="controls"><label>Study topic<select aria-label="Study topic" value={topic}
            onChange={e=>setTopic(e.target.value)}>{Object.entries(labels).map(([id,text])=><option key={id} value={id}>{text}</option>)}</select></label>
          <label>Expiry<select aria-label="Expiry" value={ttl} onChange={e=>setTTL(Number(e.target.value))}>
            <option value={5}>5 seconds — expiry experiment</option><option value={3600}>1 hour</option><option value={86400}>1 day</option>
          </select></label></div>
          <label>Approved note<input aria-label="Approved note" value={note} maxLength={240} onChange={e=>setNote(e.target.value)}/></label>
          <label className="answer"><input type="checkbox" checked={approved} onChange={e=>setApproved(e.target.checked)}/>
            I approve remembering this topic and note for recommendations until expiry.
            Expired records remain inspectable until I forget or reset them.</label>
          <button disabled={busy || !approved} onClick={()=>void act(async()=>{
            await scoped(profile,"/memory",post({topic_id:topic,note,approved,ttl_seconds:ttl}));await refresh(profile);
          })}>Remember approved topic</button>
          <button disabled={busy} onClick={()=>void act(()=>refresh(profile))}>Start a new recommendation request</button>
          <button disabled={busy} onClick={()=>void act(async()=>{
            await scoped(profile,"/memory",{method:"DELETE"});await refresh(profile);
          })}>Reset this learner's memory</button></div>
        <div className="cards">{memories.map(row=><article className="panel" key={row.id}>
          <span className="pill">{row.status}</span><h3>{labels[row.topic_id]}</h3><p>{row.note}</p>
          <p>Revision {row.revision} · expires {new Date(row.expires_at*1000).toLocaleTimeString()}</p>
          <button disabled={busy || !approved} onClick={()=>void act(async()=>{
            await scoped(profile,`/memory/${row.id}`,{...post({topic_id:row.topic_id,note,approved,
              ttl_seconds:ttl,expected_revision:row.revision}),method:"PUT"});await refresh(profile);
          })}>Replace with approved note above</button>
          <button disabled={busy} onClick={()=>void act(async()=>{
            await scoped(profile,`/memory/${row.id}`,{method:"DELETE"});await refresh(profile);
          })}>Forget this topic</button></article>)}</div>
        <div className="panel"><h2>Next-session recommendations</h2>
          <p>Only active, learner-approved preferences influence this new request. This is not a diagnosis or mastery score.</p>
          {recommendations.length ? <ul>{recommendations.map(row=><li key={row.topic_id}>{row.title}</li>)}</ul> :
            <p>No active approved weak-topic memory.</p>}</div>
      </>}
    </>}
    {chapter.number === 8 && <>
      <div className="panel controls"><label>Question<input aria-label="Retrieval question" value={question}
        maxLength={240} onChange={e=>{setQuestion(e.target.value);setAnswer(null);}}/></label>
        <label>Retrieved chunks<select aria-label="Retrieved chunks" value={limit} onChange={e=>{setLimit(Number(e.target.value));setAnswer(null);}}>
          {[1,4,8,12].map(n=><option key={n}>{n}</option>)}</select></label>
        <label>Evidence fixture<select aria-label="Evidence fixture" value={scenario} onChange={e=>{setScenario(e.target.value);setAnswer(null);}}>
          <option value="base">Current original source</option><option value="missing-source">Missing supporting source</option>
        </select></label>
        <label className="answer"><input type="checkbox" checked={allowDraft} onChange={e=>{setAllowDraft(e.target.checked);setAnswer(null);}}/>
          Explicitly preview original author-draft evidence; this is not independent approval.</label>
        <button disabled={busy} onClick={()=>void act(async()=>{
          setAnswer(null);setAnswer(await api<Answer>("/retrieval/answer",post({
            question,top_k:limit,allow_draft_preview:allowDraft,scenario})));
        })}>Run grounded retrieval</button></div>
      {chunks && <div className="panel"><h3>Six original supported questions</h3><div className="sample-questions">
        {chunks.questions.map(q=><button key={q} onClick={()=>{setQuestion(q);setAnswer(null);}}>{q}</button>)}
      </div></div>}
      {answer && <div className="panel"><h2>Answer: {answer.status}</h2><p className="reason">{answer.reason_code}</p>
        <ol className="stage-flow">{answer.stages.map(stage=><li key={stage}>{stage.replaceAll("-"," ")}</li>)}</ol>
        <p><strong>{answer.answer ?? "No supported answer returned."}</strong></p>
        <p>{answer.model} · {answer.source_status}</p>
        {answer.citation && <div className="evidence"><h3>Exact source citation</h3>
          <p>{answer.citation.document_id} · characters [{answer.citation.start}, {answer.citation.end})</p>
          <blockquote>{answer.citation.quote}</blockquote><code>{answer.citation.source_sha256}</code></div>}
        <h3>Actually retrieved evidence — scores are not truth probabilities</h3>
        {answer.hits.map(hit=><details className="source panel" key={hit.id}><summary>{hit.title} · score {hit.score.toFixed(3)}</summary>
          <p>Chunk {hit.id} · [{hit.start}, {hit.end}) · {hit.review_status}</p><pre>{hit.text}</pre></details>)}</div>}
      <details className="panel"><summary>Inspect the ingested chunk index ({chunks?.chunks.length ?? 0} chunks)</summary>
        <button disabled={busy} onClick={()=>void act(async()=>setChunks(await api<ChunkList>("/retrieval/ingest",post({}))))}>
          Re-ingest original bundled sources</button>
        {chunks?.chunks.map(chunk=><details className="source panel" key={chunk.id}><summary>{chunk.id}</summary>
          <p>Exact source characters [{chunk.start}, {chunk.end}) · {chunk.review_status}</p>
          <code>{chunk.source_sha256}</code><pre>{chunk.text}</pre></details>)}</details>
    </>}
    {chapter.number === 9 && <>
      {graph && <div className="panel"><h2>Maya's prerequisite map</h2><p>Arrows mean “study this first”, not official protocol dependencies.</p>
        <Diagram graph={graph}/><p>{graph.authorship}</p>
        <details><summary>Inspect graph provenance and relation explanations</summary>
          <p>Review state: {graph.review_status}</p><p>Graph SHA-256: <code>{graph.graph_sha256}</code></p>
          <p>Corpus SHA-256: <code>{graph.corpus_sha256}</code></p>
          <ul>{graph.edges.map(edge=><li key={`${edge.source}-${edge.target}`}>
            <strong>{labels[edge.source]} → {labels[edge.target]}</strong>: {edge.reason}</li>)}</ul>
          {graph.nodes.map(node=><p key={node.id}>{node.title}: <code>{node.source_sha256}</code></p>)}
        </details></div>}
      <div className="panel controls"><label>Target lesson<select aria-label="Target lesson" value={target}
        onChange={e=>{setTarget(e.target.value);setPlan(null);}}>{graph?.nodes.map(node=><option key={node.id} value={node.id}>{node.title}</option>)}</select></label>
        <label>Node allowance<select aria-label="Node allowance" value={budget} onChange={e=>{setBudget(Number(e.target.value));setPlan(null);}}>
          {[1,2,3,4,5,6].map(n=><option key={n}>{n}</option>)}</select></label>
        <label>Graph fixture<select aria-label="Graph fixture" value={scenario} onChange={e=>{setScenario(e.target.value);setPlan(null);}}>
          <option value="base">Original graph</option><option value="cycle">Injected cycle</option><option value="missing-node">Missing node</option>
        </select></label><button disabled={busy || !graph} onClick={()=>void act(async()=>{
          setPlan(null);setPlan(await api<Plan>("/graph/plan",post({target,max_nodes:budget,scenario})));
        })}>Compare lookup and graph</button></div>
      <p>Controlled failure fixtures never mutate the original graph.</p>
      {plan && <div className="panel"><h2>Plan: {plan.status}</h2><p className="reason">{plan.reason_code}</p>
        <div className="stats"><article><strong>{plan.direct_lookup.length}</strong><span>direct-lookup lesson</span></article>
          <article><strong>{plan.graph_added_ids.length}</strong><span>prerequisites added by traversal</span></article>
          <article><strong>{plan.admitted_nodes.length}</strong><span>admitted nodes / allowance {budget}</span></article></div>
        <h3>{plan.status==="completed" ? "Prerequisite-first lesson order" : "Partial work — not a complete plan"}</h3>
        <ol>{plan.ordered_lessons.map(node=><li key={node.id}><strong>{node.title}</strong><p>Objectives: {node.objective_ids.join(", ")}</p></li>)}</ol>
        <ul>{plan.limitations.map(text=><li key={text}>{text}</li>)}</ul></div>}
    </>}
    {busy && <p role="status">Working through the real service boundary...</p>}
  </section>;
}
