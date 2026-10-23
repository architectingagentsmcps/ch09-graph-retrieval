import assert from "node:assert/strict";
import {mkdirSync,readFileSync,writeFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {chromium} from "playwright";

const root=fileURLToPath(new URL("../../",import.meta.url));
const chapter=JSON.parse(readFileSync(join(root,"chapter.json"),"utf8"));
const base=process.env.BASE_URL ?? `http://127.0.0.1:${chapter.port}`;
const out=join(root,"docs/evidence"),images=join(root,"screenshots");
mkdirSync(out,{recursive:true});mkdirSync(images,{recursive:true});
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
const checks=[];
try {
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:"reduce"});
  const page=await context.newPage(),errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  await page.goto(base);
  await page.getByRole("heading",{name:chapter.title,exact:true}).waitFor();
  await page.screenshot({path:join(images,"overview-desktop.png"),fullPage:true});
  checks.push("chapter-specific overview");
  await page.getByRole("button",{name:"Chapter lab",exact:true}).click();
  if(chapter.number===7){
    await page.getByRole("button",{name:"Create local learner",exact:true}).click();
    await page.getByRole("heading",{name:"Approve a weak-topic preference",exact:true}).waitFor();
    assert.ok(await page.getByRole("button",{name:"Remember approved topic",exact:true}).isDisabled());
    await page.getByRole("checkbox",{name:/I approve remembering/}).check();
    await page.getByRole("button",{name:"Remember approved topic",exact:true}).click();
    await page.locator(".cards article").first().waitFor();
    await page.screenshot({path:join(images,"approved-memory-desktop.png"),fullPage:true});
    checks.push("explicit approval required and actual stored memory visible");
    await page.getByLabel("Fictional learner",{exact:true}).fill("Jamal");
    await page.getByRole("button",{name:"Create local learner",exact:true}).click();
    await page.getByText("No active approved weak-topic memory.",{exact:true}).waitFor();
    assert.equal(await page.locator(".cards article").count(),0);
    await page.getByLabel("Active learner",{exact:true}).selectOption({label:"Maya"});
    await page.locator(".cards article").first().waitFor();
    checks.push("two local learners see isolated memory");
    await page.getByRole("button",{name:"Reset this learner's memory",exact:true}).click();
    await page.getByText("No active approved weak-topic memory.",{exact:true}).waitFor();
    assert.equal(await page.locator(".cards article").count(),0);
    checks.push("reset changes subsequent recommendation request");
    await page.getByRole("button",{name:"Remember approved topic",exact:true}).click();
    await page.locator(".cards article").first().waitFor();
  }else if(chapter.number===8){
    await page.getByRole("button",{name:"Run grounded retrieval",exact:true}).click();
    await page.getByText("DRAFT_PREVIEW_APPROVAL_REQUIRED",{exact:true}).waitFor();
    await page.getByRole("checkbox",{name:/Explicitly preview original author-draft/}).check();
    await page.getByRole("button",{name:"Run grounded retrieval",exact:true}).click();
    await page.getByRole("heading",{name:"Answer: completed",exact:true}).waitFor();
    await page.getByRole("heading",{name:"Exact source citation",exact:true}).waitFor();
    checks.push("draft admission and real grounded citation");
    await page.getByLabel("Evidence fixture",{exact:true}).selectOption("missing-source");
    await page.getByRole("button",{name:"Run grounded retrieval",exact:true}).click();
    await page.getByText("INSUFFICIENT_EVIDENCE",{exact:true}).waitFor();
    checks.push("missing supporting source abstains visibly");
    await page.getByLabel("Evidence fixture",{exact:true}).selectOption("base");
    await page.getByRole("button",{name:"Run grounded retrieval",exact:true}).click();
    await page.getByRole("heading",{name:"Answer: completed",exact:true}).waitFor();
  }else{
    await page.getByRole("button",{name:"Compare lookup and graph",exact:true}).click();
    await page.getByRole("heading",{name:"Plan: completed",exact:true}).waitFor();
    assert.equal(await page.locator(".next-graph rect").count(),6);
    await page.getByText("Inspect graph provenance and relation explanations",{exact:true}).click();
    await page.getByText("Review state: author-draft",{exact:true}).waitFor();
    await page.getByText("Inspect graph provenance and relation explanations",{exact:true}).click();
    checks.push("actual six-node diagram and prerequisite-first plan");
    for(const [scenario,reason] of [["cycle","GRAPH_CYCLE"],["missing-node","GRAPH_MISSING_NODE"]]){
      await page.getByLabel("Graph fixture",{exact:true}).selectOption(scenario);
      await page.getByRole("button",{name:"Compare lookup and graph",exact:true}).click();
      await page.getByText(reason,{exact:true}).waitFor();
    }
    await page.getByLabel("Graph fixture",{exact:true}).selectOption("base");
    await page.getByLabel("Node allowance",{exact:true}).selectOption("1");
    await page.getByRole("button",{name:"Compare lookup and graph",exact:true}).click();
    await page.getByText("NODE_BUDGET_EXHAUSTED",{exact:true}).waitFor();
    checks.push("cycle, missing node and node-budget failures explicit");
    await page.getByLabel("Node allowance",{exact:true}).selectOption("6");
    await page.getByRole("button",{name:"Compare lookup and graph",exact:true}).click();
    await page.getByRole("heading",{name:"Plan: completed",exact:true}).waitFor();
  }
  await page.screenshot({path:join(images,"chapter-lab-desktop.png"),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:join(images,"chapter-lab-mobile.png"),fullPage:true});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  checks.push("390px layout has no document-level horizontal overflow");
  await page.setViewportSize({width:1440,height:1000});
  await page.getByRole("button",{name:"Compare policies",exact:true}).click();
  await page.getByRole("button",{name:"Compare all three",exact:true}).click();
  await page.locator(".status.completed").first().waitFor();
  assert.equal(await page.locator(".status.completed").count(),3);
  checks.push("common three-policy baseline preserved");
  await page.getByRole("button",{name:"APIs",exact:true}).click();
  const schema=await (await fetch(`${base}/api/openapi.json`)).json();
  const count=Object.values(schema.paths).reduce((n,path)=>n+Object.keys(path).filter(
    method=>["get","post","put","patch","delete"].includes(method)).length,0);
  await page.locator(".api-list article").first().waitFor();
  assert.equal(await page.locator(".api-list article").count(),count);
  const swagger=await context.newPage();await swagger.goto(`${base}/api/docs`);
  await swagger.locator(".swagger-ui .opblock").first().waitFor();await swagger.close();
  checks.push("all actual API methods, including PUT/DELETE, and self-hosted Swagger");
  await page.getByRole("button",{name:"Knowledge Base",exact:true}).click();
  await page.getByRole("button",{name:"Concept Preview",exact:true}).click();
  await page.locator(".flashcard").first().click();
  assert.equal(await page.locator(".flashcard").first().getAttribute("aria-pressed"),"true");
  await page.screenshot({path:join(images,"concept-preview-desktop.png"),fullPage:true});
  await page.getByRole("button",{name:"Code Explained",exact:true}).click();
  await page.getByText("chapter_features.py",{exact:true}).waitFor();
  checks.push("specific flashcards and actual code inspection");
  await page.getByRole("button",{name:"Check My Understanding",exact:true}).click();
  for(const [i,q] of chapter.questions.entries())
    await page.locator("fieldset").nth(i).getByRole("radio").nth(q.correct).check();
  await page.getByRole("button",{name:"Check my answers",exact:true}).click();
  await page.getByText(/7\s*\/\s*7.*formative practice/).waitFor();
  checks.push("seven original chapter-specific questions graded");
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,"browser.json"),JSON.stringify({status:"passed",chapter:chapter.number,
    checks,page_errors:errors,scope:"Author-machine browser acceptance, not independent learner proof"},null,2)+"\n");
  console.log(JSON.stringify({status:"passed",chapter:chapter.number,checks:checks.length}));
}finally{await browser.close();}
