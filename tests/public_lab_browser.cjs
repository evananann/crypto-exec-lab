/* Run the actual public-page script against a small deterministic DOM fixture. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {webcrypto} = require("node:crypto");
const root = process.argv[2];
const catalog = JSON.parse(fs.readFileSync(path.join(root, "site.json")));
const script = fs.readFileSync(path.join(root, "public-lab.js"), "utf8");

class Element {
  constructor(tag="div") { this.tagName=tag; this.children=[]; this.listeners={}; this.hidden=false; this.value=""; this.textContent=""; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=[...nodes]; this.textContent=""; }
  removeAttribute(key) { delete this[key]; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  dispatchEvent(event) { for (const fn of this.listeners[event.type] || []) fn(event); }
}
function app(query="", fetcher) {
  const elements = new Map();
  const get = id => { if (!elements.has(id)) elements.set(id,new Element()); return elements.get(id); };
  get("answer").hidden=true;
  get("research-catalog").textContent=JSON.stringify(catalog);
  get("measurements").tHead=new Element("thead"); get("measurements").tBodies=[new Element("tbody")];
  get("question").disabled=true;get("read-answer").disabled=true;
  const requests=[];
  const context={document:{getElementById:get,createElement:tag=>new Element(tag)},location:{href:"https://example.test/research/index.html"+query},URL,AbortController,TextDecoder,Uint8Array,ArrayBuffer,crypto:webcrypto,Event:class{constructor(type){this.type=type;}},fetch:async (url, options)=>{
    requests.push(url);
    if (fetcher) return fetcher(url,options);
    const raw=fs.readFileSync(path.join(root,url));
    return {ok:true,arrayBuffer:async()=>Uint8Array.from(raw).buffer};
  }};
  vm.runInNewContext(script,context,{filename:"public-lab.js"});
  return {get,requests,select(id){get("question").value=id;get("question").dispatchEvent({type:"change"});},load(){return get("read-answer").listeners.click[0]();}};
}
const until=async test=>{for(let n=0;n<2000;n++){if(test())return;await new Promise(resolve=>setTimeout(resolve,1));}throw Error("Browser fixture did not settle");};
const response=raw=>({ok:true,arrayBuffer:async()=>Uint8Array.from(raw).buffer});

(async()=>{
  const a=app();
  assert.equal(a.requests.length,0);
  for (const q of catalog.questions) {
    a.select(q.id);assert.equal(a.get("answer").hidden,true);
    await a.load();
    assert.equal(a.get("answer").hidden,false,q.id);
    assert.equal(a.get("answer-title").textContent,q.question);
    const payload=JSON.parse(fs.readFileSync(path.join(root,q.path)));
    assert.equal(a.get("answer-conclusion").textContent,payload.answers[0].conclusion);
    assert.equal(a.get("measurements").tBodies[0].children.length,payload.answers[0].rows.length);
    const expected=fs.readFileSync(path.join(root,"questions",q.id+".md"),"utf8").split("\n").filter(line=>line.startsWith("|")).slice(2).map(line=>line.split("|").slice(1,-1).map(value=>value.trim().replaceAll("_"," ").toLowerCase()));
    const observed=a.get("measurements").tBodies[0].children.map(row=>row.children.map(cell=>cell.textContent.trim().replaceAll("_"," ").toLowerCase()));
    assert.deepEqual(observed,expected,q.id+" displayed measurements differ from the verified printable source");
    assert.equal(a.get("read-answer").disabled,false);
  }
  a.select("");assert.equal(a.get("answer").hidden,true);assert.equal(a.get("read-answer").disabled,true);
  for (const query of ["?question=unregistered", "?question=forecast_value&question=development_models", "?question=forecast_value&fee=0"]) {
    const unsupported=app(query);assert.equal(unsupported.requests.length,0);assert.equal(unsupported.get("answer").hidden,true);
    assert.match(unsupported.get("status").textContent,/Unsupported/);
  }
  const deep=app("?question=development_models");
  await until(()=>!deep.get("answer").hidden);
  assert.equal(deep.get("answer-title").textContent,catalog.questions.find(q=>q.id==="development_models").question);
  const tampered=app("",async()=>response(Buffer.from('{"deployment_authorized":true}')));
  tampered.select("forecast_value");await tampered.load();assert.equal(tampered.get("answer").hidden,true);
  assert.match(tampered.get("status").textContent,/withheld/);assert.equal(tampered.get("read-answer").disabled,false);
  for(const fail of [async()=>({ok:false}),async()=>{throw Error("offline");}]) {
    const broken=app("",fail);broken.select("forecast_value");await broken.load();
    assert.equal(broken.get("answer").hidden,true);assert.match(broken.get("status").textContent,/withheld/);
  }
  const held=[];
  const racing=app("",url=>new Promise(resolve=>held.push({url,resolve})));
  racing.select("forecast_value");const first=racing.load();
  racing.select("development_models");const second=racing.load();
  held[1].resolve(response(fs.readFileSync(path.join(root,held[1].url))));await second;
  const expected=racing.get("answer-title").textContent;
  held[0].resolve(response(fs.readFileSync(path.join(root,held[0].url))));await first;
  assert.equal(racing.get("answer-title").textContent,expected);assert.equal(racing.get("answer").hidden,false);
  const cancellation=app("",url=>new Promise(resolve=>held.push({url,resolve})));
  cancellation.select("forecast_value");const inflight=cancellation.load();
  cancellation.select("");const pending=held.at(-1);pending.resolve(response(fs.readFileSync(path.join(root,pending.url))));await inflight;
  assert.equal(cancellation.get("answer").hidden,true);assert.equal(cancellation.get("read-answer").disabled,true);
  console.log("All eight scoped answers, unsupported links, corrupt/network failures and stale response races passed.");
})().catch(error=>{console.error(error);process.exitCode=1;});
