"use strict";
(() => {
  const byId = id => document.getElementById(id);
  const select = byId("question"), button = byId("read-answer"), status = byId("status");
  let catalog, generation = 0, pending;
  const require = ok => { if (!ok) throw new Error("Invalid retained evidence"); };
  const text = (tag, value) => { require(typeof value === "string"); const node = document.createElement(tag); node.textContent = value; return node; };
  const reset = () => {
    generation += 1;
    if (pending) pending.abort();
    byId("answer").hidden = true;
    for (const id of ["answer-family", "answer-title", "answer-scope", "answer-window", "answer-conclusion", "answer-code", "next-action", "answer-controls", "limitations", "sources"]) byId(id).replaceChildren();
    byId("measurements").tHead.replaceChildren();
    byId("measurements").tBodies[0].replaceChildren();
    for (const id of ["answer-json", "answer-print", "answer-link"]) byId(id).removeAttribute("href");
  };
  function display(value, format) {
    if (value === null) return "Unestablished";
    if (typeof value === "boolean") return value ? "Yes" : "No";
    if (format === "decimal6" || format === "decimal9") { require(typeof value === "number" && Number.isFinite(value)); return value.toFixed(format === "decimal9" ? 9 : 6); }
    if (format === "integer") { require(Number.isSafeInteger(value)); return String(value); }
    if (format === "boolean") { require(typeof value === "boolean"); return value ? "Yes" : "No"; }
    require(format === "text" && ["string", "number", "boolean"].includes(typeof value));
    return String(value);
  }
  function render(bundle, question) {
    require(bundle.kind === "SCOPED_RETAINED_RESEARCH_LIBRARY_V1" && bundle.selection === question.id);
    require(Array.isArray(bundle.answers) && bundle.answers.length === 1);
    const a = bundle.answers[0];
    require(a.status === "VERIFIED_RETAINED_ANSWER" && a.question_id === question.id);
    require(a.canonical_question === question.question && a.interpreted_scope === question.scope);
    require(a.decision === "DO_NOT_DEPLOY" && a.deployment_authorized === false && a.formal_conclusion_authorized === false && a.research_advancement_authorized === false && a.new_study_created === false && a.new_observations === 0 && a.live_status_checked === false && a.account_actions_performed === 0);
    byId("answer-family").textContent = a.evidence_family.replaceAll("_", " ");
    byId("answer-title").textContent = a.canonical_question;
    byId("answer-scope").textContent = a.interpreted_scope;
    byId("answer-window").textContent = a.evidence_window;
    byId("answer-conclusion").textContent = a.conclusion;
    byId("answer-code").textContent = a.finding;
    byId("next-action").textContent = a.next_action;
    for (const [key, target] of [["controls", "answer-controls"], ["limitations", "limitations"]]) {
      require(Array.isArray(a[key]) && a[key].length > 0);
      for (const value of a[key]) byId(target).append(text("li", value));
    }
    require(Array.isArray(a.columns) && a.columns.length > 0 && Array.isArray(a.rows));
    const header = document.createElement("tr");
    for (const column of a.columns) header.append(text("th", column.label));
    byId("measurements").tHead.append(header);
    for (const row of a.rows) {
      const tr = document.createElement("tr");
      for (const column of a.columns) tr.append(text("td", display(row[column.key], column.format)));
      byId("measurements").tBodies[0].append(tr);
    }
    require(Array.isArray(a.sources) && a.sources.length > 0);
    for (const source of a.sources) {
      const url = new URL(source.url);
      require(url.origin === "https://github.com" && url.pathname.startsWith("/evananann/crypto-exec-lab/"));
      const link = text("a", source.label); link.href = url.href; link.rel = "noopener";
      const li = document.createElement("li"); li.append(link); byId("sources").append(li);
    }
    byId("answer-json").href = question.path;
    byId("answer-json").download = question.id + ".json";
    byId("answer-print").href = "questions/" + question.id + ".html";
    const link = new URL(location.href); link.search = ""; link.searchParams.set("question", question.id);
    byId("answer-link").href = link.href;
    byId("answer").hidden = false;
  }
  async function load() {
    reset();
    const token = generation;
    const question = catalog.questions.find(q => q.id === select.value);
    if (!question) { status.textContent = "Choose a supported question. No conclusion has been selected."; return; }
    pending = new AbortController(); button.disabled = true;
    status.textContent = "Checking the saved answer's pinned bytes…";
    try {
      const response = await fetch(question.path, {signal: pending.signal, cache: "no-store"});
      require(response.ok);
      const raw = await response.arrayBuffer(); require(raw.byteLength <= 4 * 1024 * 1024);
      const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", raw)), v => v.toString(16).padStart(2, "0")).join("");
      require(hash === question.sha256);
      const bundle = JSON.parse(new TextDecoder("utf-8", {fatal:true}).decode(raw));
      if (token !== generation) return;
      render(bundle, question);
      status.textContent = "Saved answer verified against the build's pinned bytes. No experiment or live check was run.";
    } catch (error) {
      if (token !== generation) return;
      reset();
      button.disabled = !select.value;
      status.textContent = "Answer withheld: the saved evidence could not be loaded or did not match this build. No fallback result is shown.";
    } finally { if (token === generation) button.disabled = !select.value; }
  }
  select.addEventListener("change", () => {
    reset();
    const q = catalog.questions.find(q => q.id === select.value);
    byId("scope-preview").textContent = q ? q.scope : "Choose an explicit experiment scope.";
    status.textContent = "Selection changed. Read the selected conclusion to check its saved evidence.";
    button.disabled = !q;
  });
  button.addEventListener("click", load);
  try {
    catalog = JSON.parse(byId("research-catalog").textContent);
    require(catalog.kind === "STATIC_RETAINED_RESEARCH_WORKFLOW_V1" && catalog.decision === "DO_NOT_DEPLOY");
    require(Array.isArray(catalog.questions) && catalog.questions.length === 8 && new Set(catalog.questions.map(q => q.id)).size === 8);
    for (const q of catalog.questions) {
      require(/^[a-z_]+$/.test(q.id) && q.path === "questions/" + q.id + ".json" && /^[0-9a-f]{64}$/.test(q.sha256));
      const option = text("option", q.question); option.value = q.id; select.append(option);
    }
    byId("as-of").textContent = catalog.as_of;
    select.disabled = false;
    status.textContent = "Choose a supported question. No conclusion has been selected.";
    const parameters = new URL(location.href).searchParams;
    const requested = parameters.getAll("question");
    if ([...parameters.keys()].some(key => key !== "question")) {
      reset(); status.textContent = "Unsupported link parameters. Choose a declared question; extra assumptions were not evaluated."; return;
    }
    if (requested.length) {
      if (requested.length === 1 && catalog.questions.some(q => q.id === requested[0])) {
        select.value = requested[0]; select.dispatchEvent(new Event("change")); load();
      } else { reset(); status.textContent = "Unsupported or ambiguous question link. Choose a declared scope; no conclusion was guessed."; }
    }
  } catch (error) {
    reset(); select.disabled = true; button.disabled = true;
    status.textContent = "The saved catalog is unavailable. Use the static memo; no question result is shown.";
  }
})();
