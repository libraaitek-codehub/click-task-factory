// walk.html: replays how ONE real shipped task was made, step by step (no model call, no Docker).
// Every value comes from the same data as the main page (/api/data, data.json, or the bundle baked
// into standalone-walk.html): the task's evidence file, certificate and files.
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const STATIC = !!document.querySelector('meta[name="static"]');
const pct = (x) => (x == null ? "?" : Math.round(x * 100) + "%");
const short = (s, n = 240) => { s = String(s || "").replace(/\*\*|`/g, ""); return s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s; };

async function load() {
  if (window.BUNDLE) return window.BUNDLE["data.json"];
  const r = await fetch(STATIC ? "data.json" : "/api/data");
  if (!r.ok) throw new Error("could not load the data");
  return r.json();
}

// which pipeline stages belong to which of the 11 flow steps
const STAGE_STEP = [
  [/^propose|^evolve-propose|^novelty-upstream/, "propose"],
  [/^gold|^grow-spec|^tests-static/, "dual"],
  [/^spec-trace|^hygiene/, "static"],
  [/^red-green|^arbiter|^stability|^three-state/, "redgreen"],
  [/^mutation|^api-stub|^capture-recapture|^symmetry|^ablation|^coverage/, "strong"],
  [/^spec-audit|^inter-rater|^blind-solver|^majority-vote/, "second"],
  [/^harbor-lint|^reward-probes/, "grader"],
  [/^quality-tier|^agent-zone|^selection|^REJECTED/, "zone"],
];
const stepOf = (stage) => (STAGE_STEP.find(([re]) => re.test(stage)) || [null, "learn"])[1];

const KIND = {
  too_small: "the answer was too small, so real rules were added", gold_fails_tests: "the answer failed some new tests",
  tests_wrong: "judged: the TESTS were wrong, so only the tests were rewritten", gold_wrong: "judged: the ANSWER was wrong, so only the answer was rewritten",
  spec_wrong: "judged: the SPEC was unclear, so only the spec was fixed", not_novel: "the first idea already existed in click; a new idea was drawn",
  edit_not_found: "one file edit did not apply; that file was written again", skipped: "not run in this build (checked later, see below)",
  unmeasured: "could not be measured in this build (free-model quota); shown honestly", verifier: "one grader check needed a second try",
  too_easy_for_agent: "the real agent scored above 0.9: too easy, so it was held back (staged), not shipped",
};

function verdictOf(st) {
  if (!st.length) return null;
  const bad = st.filter((s) => !s.ok && !["skipped", "unmeasured"].includes(s.kind));
  const last = st[st.length - 1];
  if (last.stage === "REJECTED" || (bad.length && !last.ok)) return ["warn", "Held back here"];
  if (bad.length) return ["warn", "Passed after a repair"];
  return ["good", "Passed"];
}

let D, FLOW, PH, MS, name, J, W, T, idx = 0, timer = null;

function ic(s) {
  if (s.ok && !s.kind) return ["good", "✓"];
  if (["skipped", "unmeasured"].includes(s.kind)) return ["grey", "–"];
  if (s.stage === "arbiter" || s.ok) return ["warn", "↺"];
  return s.stage === "REJECTED" || s.kind === "too_easy_for_agent" ? ["warn", "!"] : ["bad", "✗"];
}

function chips(ids) {
  return ids.map((m) => `<span class="mchip" title="${esc(MS[m] ? MS[m].title + " (rank " + MS[m].rank + " of 72)" : m)}">${esc(m)}</span>`).join("");
}

// the three boxes of a step: what goes in, what the factory does, what comes out (real values)
function boxes(id) {
  const n = J.numbers || {}, t = J.tests || {}, w = W;
  const agent = n.agent || {}, probes = n.probes || {}, ex = T.exploits || {};
  const IN = {
    pick: `<p>click 8.5.1 at commit <code>${esc((w.base_commit || "").slice(0, 8))}</code>, where all ~2,400 old tests pass.</p><p>The grid: 8 areas of click × 6 behaviour shapes.</p>`,
    propose: `<p>The chosen cell <b>${esc(J.cell)}</b>, click's real open issues for that area, and lessons from earlier runs.</p>`,
    spec: `<p>The accepted idea: user story, ${esc(J.rules)} numbered rules and the public interface.</p>`,
    dual: `<p>The spec only. Writer A gets it to write the answer; writer B gets it to write the hidden tests. Neither sees the other.</p>`,
    static: `<p>The spec, the hidden tests and the answer, as text. Nothing is run yet.</p>`,
    redgreen: `<p>A clean Docker container with click, the answer patch and ${esc(t.feature)} new tests + ${esc((t.regression || 0).toLocaleString())} old tests.</p>`,
    strong: `<p>The answer that passed, and the hidden tests.</p>`,
    second: `<p>The spec and the tests, blinded: the checker does not see the answer or which model wrote it.</p>`,
    grader: `<p>The finished package in Harbor format, and 17 ways to cheat it.</p>`,
    zone: `<p>The instruction only, given to a real AI agent (terminus-2 + ${esc(agent.model || "Claude Haiku")}) inside Docker.</p>`,
    learn: `<p>Every result of every step, and every file of the task.</p>`,
  }[id];
  let OUT = "";
  if (id === "pick" && J.simple) {
    OUT = `<div class="kv"><b>Cell</b><span>${esc(J.cell)}</span>
      <b>Chosen by</b><span><b>us, by hand</b>: the demo is built around a hand-made IntRange example, so its cell is fixed in <code>scripts/offline_demo.py</code>, not drawn by the seed</span>
      <b>Models</b><span>saved, scripted answers (no key, no cost); every check runs for real</span></div>`;
  } else if (id === "pick") {
    const c = J.candidate || {}, p = J.plan || {};
    const how = p.seed != null ? `the seed (<code>${esc(p.seed)}</code>) drew it, Sudoku style: this run drew ${(p.cells || []).length} cells in batches of up to 6`
      : `<b>us, by hand</b>: this run was given a list of ${(p.cells || []).length} cells and no seed`;
    OUT = `<div class="kv"><b>Cell</b><span>${esc(J.cell)}</span><b>Chosen by</b><span>${how}</span>
      ${J.cell_note ? `<b>Relabelled</b><span>${esc(J.cell_note)}</span>` : ""}<b>Run</b><span><code>${esc(J.run)}</code></span>
      ${c.number ? `<b>Candidate</b><span>${c.number} of ${c.of} in that run</span>` : ""}
      <b>Plan fixed</b><span>${esc((p.registered_at || "").replace("T", " ").slice(0, 16))}, before the run (pre-registered)</span>
      <b>Writer</b><span>${esc(p.writer_model || "")}</span><b>Checker</b><span>${esc(p.checker_model || "")}</span></div>`;
  } else if (id === "propose") {
    const nov = n.novel_on_main || {};
    OUT = `<p><b>${esc(J.title || w.title)}</b></p><p>${esc(short(J.user_story, 300))}</p>
      <div class="kv"><b>Rules</b><span>${esc(J.rules)}</span>
      <b>New?</b><span>${nov.total ? `${nov.count} of ${nov.total} feature tests pass on upstream click main, so it is new` : "checked"}</span>
      ${J.source_issue ? `<b>Real issue</b><span>${esc(J.source_issue)}</span>` : ""}${J.issue_note ? `<b>Issue note</b><span>${esc(J.issue_note)}</span>` : ""}</div>`;
  } else if (id === "spec") {
    OUT = `<p>The instruction (<code>instruction.md</code>) is built by code in fixed parts:</p>
      <p>${w.parts.map((p, i) => `<span class="wpill">${i + 1}. ${esc(p)}</span>`).join(" ")}</p>
      <ul>${w.rules.slice(0, 3).map((r) => `<li><b>${esc(r.id)}</b> ${esc(short(r.text, 150))}</li>`).join("")}</ul>
      <p style="margin-top:6px;color:var(--muted)">… and ${Math.max(0, w.rules.length - 3)} more rules. Each rule is checked by hidden tests.</p>`;
  } else if (id === "dual") {
    const add = w.files.reduce((a, f) => a + f.added, 0);
    OUT = `<div class="nums"><div><span class="big-num">${w.files.length}</span><small>files of click changed by the answer</small></div>
      <div><span class="big-num">+${add}</span><small>lines added</small></div><div><span class="big-num">${t.feature || w.test_names.length}</span><small>hidden tests (${w.test_names.length} test functions)</small></div></div>
      <p>${w.files.map((f) => `<code>${esc(f.path.replace("src/click/", ""))}</code> +${f.added}`).join(" · ")}</p>
      <pre>${esc(w.test_sample)}</pre>`;
  } else if (id === "static") {
    const leak = J.stages.find((s) => s.stage === "hygiene"), tr = J.stages.find((s) => s.stage === "spec-trace");
    OUT = `<ul><li>Spec-trace: every message and name the tests check is written in the spec. <b>${tr && tr.ok ? "Yes" : "see checks"}</b></li>
      <li>Hygiene: the spec does not leak the answer's code. <b>${leak && leak.ok ? "No leak" : "see checks"}</b></li></ul>`;
  } else if (id === "redgreen") {
    OUT = `<div class="nums"><div><span class="big-num" style="color:var(--bad)">${esc(t.feature)} fail</span><small>new tests on plain click (red: the feature is missing)</small></div>
      <div><span class="big-num" style="color:var(--good)">${esc(t.feature)} pass</span><small>with the answer (green)</small></div>
      <div><span class="big-num">${esc((t.regression || 0).toLocaleString())}</span><small>old click tests still pass</small></div></div>
      <p>Then remove the answer and apply it again: the tests follow it every time, and every result repeats 3 times (no flaky test).</p>`;
  } else if (id === "strong") {
    const m = n.mutation || {}, cv = n.coverage || {}, ab = n.ablation || {};
    OUT = `<div class="nums"><div><span class="big-num">${m.killed}/${m.total}</span><small>planted bugs caught (${pct(m.score)})</small></div>
      <div><span class="big-num">${cv.covered}/${cv.executable}</span><small>changed lines run by the tests</small></div>
      <div><span class="big-num">${ab.caught}/${ab.ablatable_rules}</span><small>rules knocked out, and their tests noticed</small></div>
      <div><span class="big-num">${probes.api_stub != null ? probes.api_stub.toFixed(2) : (ex["api-stub"] ?? 0).toFixed(2)}</span><small>score of an answer with the right names but no behaviour (max 0.2)</small></div></div>`;
  } else if (id === "second") {
    const a = n.audit || {}, b = n.blind_solver || {};
    OUT = `<div class="kv"><b>Audit</b><span>${a.tests_reviewed != null ? `${a.tests_reviewed} tests reviewed by ${esc(a.checker || "another AI family")}: <b>${(a.unjustified || []).length} unjustified</b>` : "not run"}</span>
      ${n.kappa != null ? `<b>Agreement</b><span>Cohen's kappa ${n.kappa} between two blinded judges</span>` : ""}
      <b>Blind solver</b><span>${b.unmeasured ? "not measured in this build (the free model's daily quota was used up); shown honestly" : `${esc(b.model || "")}: ${b.passed}/${b.total} tests passed from the spec alone`}</span></div>`;
  } else if (id === "grader" && J.simple) {
    const cheats = Object.entries(probes).filter(([k, v]) => typeof v === "number" && !["nop", "oracle", "partial", "api_stub"].includes(k));
    OUT = `<div class="nums"><div><span class="big-num">${probes.nop}</span><small>do nothing (nop)</small></div>
      <div><span class="big-num">${probes.oracle}</span><small>the answer (oracle)</small></div>
      <div><span class="big-num">${cheats.filter(([, v]) => v === 0).length}/${cheats.length}</span><small>cheats scored 0 in the pipeline's own grader</small></div></div>
      <p>Impossible twin: flip one test (<code>${esc((n.twin || {}).flipped_test || "")}</code>) and even the answer must fail. <b>${(n.twin || {}).ok ? "It did." : ""}</b></p>
      <p style="color:var(--muted)">The offline demo does not run the real Harbor tool; the 8 shipped tasks were also graded through real Harbor.</p>`;
  } else if (id === "zone" && J.simple) {
    OUT = `<p><b>Not part of the offline demo.</b> A real agent needs Docker and a paid model call, so this simple example stops before it.</p>
      <p>Every one of the 8 shipped tasks shows its real agent score (0.97 to 1.0) in the other examples.</p>`;
  } else if (id === "grader") {
    const h = n.harbor || {}, cheats = Object.entries(ex).filter(([k]) => !["control-oracle", "api-stub"].includes(k));
    const zero = cheats.filter(([, v]) => v === 0).length;
    OUT = `<div class="nums"><div><span class="big-num">${h.nop}</span><small>do nothing (nop), real Harbor</small></div>
      <div><span class="big-num">${h.oracle}</span><small>the answer (oracle), real Harbor</small></div>
      <div><span class="big-num">${zero}/${cheats.length}</span><small>cheats scored 0 through real Harbor</small></div></div>
      <p>Impossible twin: flip one test (<code>${esc((n.twin || {}).flipped_test || "")}</code>) and even the answer must fail. <b>${(n.twin || {}).ok ? "It did." : ""}</b></p>`;
  } else if (id === "zone") {
    OUT = `<div class="nums"><div><span class="big-num">${(agent.rewards || []).map((r) => r.toFixed(2)).join(" · ")}</span><small>agent score in each try</small></div>
      <div><span class="big-num">${(agent.turns || []).join(" · ")}</span><small>turns (commands) it needed</small></div>
      <div><span class="big-num">${esc(T.difficulty)}</span><small>difficulty label = the agent's real score</small></div>
      <div><span class="big-num">$${(agent.cost_usd || 0).toFixed(3)}</span><small>cost of these tries</small></div></div>`;
  } else if (id === "learn") {
    OUT = `<p>A certificate with a SHA-256 fingerprint of every file: change one byte and it no longer verifies.</p>
      ${J.simple ? `<p style="color:var(--muted)">The demo writes its task to <code>samples/offline-demo-output/</code>; the certificate is written when a task is installed in <code>tasks/</code>, as for the 8 shipped tasks.</p>` : ""}
      <div class="cert">${Object.entries(w.certificate).slice(0, 7).map(([f, h]) => `<span>${esc(f)}</span><span>${esc(h)}…</span>`).join("")}</div>
      <p style="margin-top:8px"><b>Made by:</b> ${esc(J.made_by)}</p>`;
  }
  const f = FLOW.find((x) => x.id === id);
  return `<div class="ipo"><div class="box bin"><h4>Goes in</h4>${IN}</div><div class="arrow" id="a1"><span>→</span><i></i></div>
    <div class="box bdo"><h4>The factory does <span class="busy" id="busy"></span></h4><p class="say">${esc(short(f.say, 420))}</p>
      <div class="activity" id="act" aria-label="what the factory is doing"></div></div><div class="arrow" id="a2"><span>→</span><i></i></div>
    <div class="box out"><h4>Came out (real result)</h4><div class="waiting" id="waiting">waiting for the factory…</div><div class="outbody" id="outbody">${OUT}</div></div></div>`;
}

// the work log typed out inside "The factory does": the real stages of this step, in run order;
// steps that are done by code alone (no stage of their own) describe what the code does
function actions(id, st) {
  if (st.length) return st.map((s) => { const [cls, sym] = ic(s); return { text: `${s.stage}: ${s.kind ? KIND[s.kind] || s.kind : s.what}`, cls, sym }; });
  const p = J.plan || {}, ok = (text) => ({ text, cls: "good", sym: "✓" });
  if (id === "pick") return [ok("read click's profile: 8 areas × 6 behaviour shapes"),
    ok(J.simple ? "use the demo's fixed cell (chosen by hand)" : p.seed != null ? `draw cells with seed ${p.seed}, no area or shape twice in a batch` : "take the cells we listed by hand (no seed)"),
    ok(`this task's cell: ${J.cell}`)];
  if (id === "spec") return [...W.parts.map((x, i) => ok(`write part ${i + 1}: ${x}`)), ok(`number the ${W.rules.length} rules (R1 to R${W.rules.length})`)];
  if (id === "zone" && J.simple) return [{ text: "real agent: not run in the offline demo (needs Docker and a paid model call)", cls: "grey", sym: "–" }];
  if (id === "learn") return [ok("write every step to the ledger"), ok("record every failure as a lesson for the next run"),
    ...(J.simple ? [] : [ok("fingerprint every file with SHA-256"), ok("write the certificate")])];
  return [ok("done by code")];
}

let anim = 0;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function animate(id, st) {
  const my = ++anim, live = () => my === anim && document.getElementById("act");
  const el = (x) => document.getElementById(x), card = el("step");
  card.classList.add("playing");
  ["a1", "a2"].forEach((a) => el(a).classList.remove("go"));
  el("outbody").classList.remove("shown"); el("waiting").hidden = false;
  card.querySelectorAll(".later").forEach((x) => x.classList.remove("shown"));
  el("act").innerHTML = ""; el("busy").textContent = "";
  await wait(250); if (!live()) return;
  el("a1").classList.add("go");                                   // the input travels in
  await wait(700); if (!live()) return;
  el("busy").textContent = "working…";
  for (const a of actions(id, st)) {                              // the factory works, line by line
    const row = document.createElement("div");
    row.className = "act-row"; row.innerHTML = `<span class="spin"></span><span>${esc(a.text)}</span>`;
    el("act").appendChild(row); el("act").scrollTop = el("act").scrollHeight;
    await wait(420); if (!live()) return;
    row.firstChild.className = `ic ${a.cls}`; row.firstChild.textContent = a.sym;
    await wait(130); if (!live()) return;
  }
  el("busy").textContent = "done";
  el("a2").classList.add("go");                                   // the result travels out
  await wait(650); if (!live()) return;
  el("waiting").hidden = true; el("outbody").classList.add("shown");
  await wait(450); if (!live()) return;
  card.querySelectorAll(".later").forEach((x) => x.classList.add("shown"));
  card.classList.remove("playing");
}

function notes(id) {
  const out = [];
  if (J.simple && id === "pick") out.push(`<div class="note blue">In a normal run the seed draws the cells (like a Sudoku grid): 7 of the 8 shipped tasks came from drawn cells (seeds 7 and 11); one (cli-runner-env-scope) came from a run where we listed the cells by hand.</div>`);
  if (J.simple && id === "dual") out.push(`<div class="note">This failure was <b>planted on purpose</b>: the demo first sends a broken answer, to show how the factory finds a failure and repairs only the broken part.</div>`);
  if (J.simple && id === "propose") out.push(`<div class="note blue">The demo uses lower bars than a real run, because its hand-made example is small: for example at least 10 feature tests (real runs: 25) and 1 target file (real runs: 2).</div>`);
  const inst = J.installed_from || {};
  if (id === "zone" && inst.why_staged) {
    out.push(`<div class="note">Honest note: in this run the agent found the task too easy (above 0.9), so the factory <b>held it back</b>. On ${esc(inst.installed_on)} we shipped it anyway with an honest <b>${esc(T.difficulty)}</b> label, because it passed every other check. Every task shows its real agent score.</div>`);
  }
  if (id === "learn" && (J.manual_fixes || []).length) {
    out.push(`<div class="note">Hand fixes, listed openly and then re-checked:<ul>${J.manual_fixes.map((m) => `<li>${esc(m)}</li>`).join("")}</ul></div>`);
  }
  if (id === "second" && (J.stages.find((s) => s.stage === "spec-audit") || {}).kind === "skipped" && (J.numbers.audit || {}).tests_reviewed) {
    out.push(`<div class="note blue">The audit was skipped during the build (free quota), so it was run afterwards on the shipped tests by ${esc(J.numbers.audit.checker)}.</div>`);
  }
  return out.join("");
}

function render() {
  const f = FLOW[idx], ph = PH[f.phase] || {}, c = ph.color || "#3157d5";
  document.documentElement.style.setProperty("--c", c);
  const st = J.stages.filter((s) => stepOf(s.stage) === f.id);
  const v = f.id === "zone" && J.simple ? ["warn", "Not in this demo"] : f.id === "pick" && (J.simple || (J.plan || {}).seed == null) ? ["warn", "Chosen by hand"] : f.id === "pick" ? ["good", "Drawn by the seed"] : f.id === "learn" ? (J.simple ? ["good", "Accepted by every check"] : ["good", "Certified and shipped"]) : verdictOf(st) || ["good", "Done by code"];
  const checks = st.length ? `<div class="checks later"><h4>What really happened in this step, in order (${st.length})</h4>${st.map((s) => {
    const [cls, sym] = ic(s);
    return `<div class="chk"><span class="ic ${cls}">${sym}</span><span><code>${esc(s.stage)}</code></span><span class="w">${esc(s.kind ? KIND[s.kind] || s.kind : s.what)}</span><span class="r">${chips(s.methods || [])}</span></div>`;
  }).join("")}</div>` : "";
  const final = f.id === "learn" ? `<div class="final later">
      <div><b>${esc(J.tests.feature)}</b><small>hidden feature tests</small></div><div><b>${pct((J.numbers.mutation || {}).score)}</b><small>planted bugs caught</small></div>
      <div><b>${Object.entries(T.exploits || {}).filter(([k, v]) => !["control-oracle", "api-stub"].includes(k) && v > 0).length}</b><small>cheats that scored above 0 (the names-only stub may get up to 0.2)</small></div><div><b>${esc(T.difficulty)}</b><small>difficulty (real agent)</small></div></div>` : "";
  document.getElementById("step").innerHTML = `
    <div class="sc-head"><div><span class="sc-step">Step ${idx + 1} of ${FLOW.length} · ${esc(ph.name || "")}</span>
      <h2>${esc(f.title.replace(/^\d+\.\s*/, ""))}</h2></div><span class="verdict ${v[0]}">${esc(v[1])}</span></div>
    <p class="picture">${esc(f.picture)}</p>
    ${boxes(f.id)}<div class="later">${notes(f.id)}</div>${checks}${final}
    <div class="methods-row">Methods used in this step: ${chips(f.methods)} <button class="btn small" id="replay">⟳ Replay this step</button></div>`;
  document.getElementById("replay").onclick = () => animate(f.id, st);
  animate(f.id, st);
  document.querySelectorAll("#line li").forEach((li, i) => { li.className = i < idx ? "done" : i === idx ? "on" : ""; if (li.dataset.fixed === "1") li.classList.add("fixed"); });
  document.getElementById("count").textContent = `Step ${idx + 1} of ${FLOW.length}`;
  document.getElementById("prev").disabled = idx === 0;
  document.getElementById("next").textContent = idx === FLOW.length - 1 ? "Choose another example ↺" : "Next step ▶";
}

function go(i) { idx = Math.max(0, Math.min(FLOW.length - 1, i)); render(); window.scrollTo({ top: 0, behavior: "smooth" }); }
function next() { if (idx === FLOW.length - 1) return home(); go(idx + 1); }
function play(on) {
  clearInterval(timer); timer = null;
  if (on) timer = setInterval(() => { if (idx === FLOW.length - 1) return play(false); go(idx + 1); }, +document.getElementById("speed").value * 1000);
  document.getElementById("auto").checked = !!on;
}
function home() { play(false); document.getElementById("walk").hidden = true; document.getElementById("start").hidden = false; }

function start() {
  const S = D.simple || {};
  if (S.journey && name === S.journey.name) { J = S.journey; W = S.walk; T = S.task; }
  else { J = D.journeys[name]; W = D.walk[name]; T = D.tasks.find((t) => t.name === name); }
  document.getElementById("replaynote").innerHTML = J.simple
    ? `▶ <b>Simple example</b> · task <b>${esc(name)}</b> · a real run of every pipeline stage in Docker by <code>scripts/offline_demo.py</code>, with saved (scripted) model answers, so it needs no key · cell chosen by hand · lower bars than a real run · evidence <code>evidence/${esc(J.evidence_file)}</code> · nothing is run now`
    : `▶ <b>Replay of a real run</b> · task <b>${esc(name)}</b> · run <code>${esc(J.run)}</code> · from its saved evidence (<code>evidence/${esc(J.evidence_file)}</code>) · nothing is run now`;
  document.getElementById("line").innerHTML = FLOW.map((f, i) => {
    const st = J.stages.filter((s) => stepOf(s.stage) === f.id);
    const fixed = st.some((s) => !s.ok && !["skipped", "unmeasured"].includes(s.kind));
    return `<li data-i="${i}" data-fixed="${fixed ? 1 : 0}" style="--c:${(PH[f.phase] || {}).color}" title="${esc(f.title)}"><div class="dot">${i + 1}</div><div class="lbl">${esc(f.title.replace(/^\d+\.\s*/, ""))}</div></li>`;
  }).join("");
  document.querySelectorAll("#line li").forEach((li) => li.onclick = () => go(+li.dataset.i));
  document.getElementById("start").hidden = true; document.getElementById("walk").hidden = false;
  go(0);
  play(document.getElementById("auto").checked);
}

// ------------------------------------------------ the start: input (seed) -> the draw -> pick a task
function setupDraw(pick) {
  const $ = (x) => document.getElementById(x);
  const runs = D.runs || [], S = D.simple || {};
  const R7 = runs.find((r) => r.seed === 7), R11 = runs.find((r) => r.seed === 11), RH = runs.find((r) => r.seed == null);
  const choices = [
    R7 && { key: "7", label: "Seed 7", sub: `${R7.candidates.filter((c) => c.task).length} shipped · ${R7.run}`, run: R7 },
    R11 && { key: "11", label: "Seed 11", sub: `${R11.candidates.filter((c) => c.task).length} shipped · learning order (--adaptive)`, run: R11 },
    RH && { key: "hand", label: "Cells listed by hand", sub: `${RH.candidates.filter((c) => c.task).length} shipped · no seed`, run: RH },
    S.journey && { key: "simple", label: "Simple demo", sub: "no key · cell chosen by hand" },
  ].filter(Boolean);
  let mode = "7", wanted = "";
  $("runs").innerHTML = choices.map((c) => `<button class="runchip" data-k="${c.key}"><b>${esc(c.label)}</b><small>${esc(c.sub)}</small></button>`).join("");
  const sync = () => {
    const free = $("free").checked;
    $("seed").disabled = !free || mode === "hand" || mode === "simple"; $("cand").disabled = !free || mode === "hand" || mode === "simple";
    document.querySelectorAll(".runchip").forEach((b) => b.classList.toggle("on", !free && b.dataset.k === mode));
    const sd = $("seed").value, cd = $("cand").value;
    $("cmd").textContent = mode === "simple" && !free ? "python scripts/offline_demo.py"
      : mode === "hand" && !free ? "python scripts/run_cells.py   (the 4 cells are listed in the script, no seed)"
      : `python -m factory run --tasks ${!free && mode === "11" ? 2 : !free && mode === "7" ? 5 : 5} --candidates ${cd} --seed ${sd}${!free && mode === "11" ? " --adaptive --agent-zone" : ""}`;
  };
  document.querySelectorAll(".runchip").forEach((b) => b.onclick = () => {
    mode = b.dataset.k; wanted = ""; $("free").checked = false;
    const c = choices.find((x) => x.key === mode);
    if (c.run && c.run.seed != null) { $("seed").value = c.run.seed; $("cand").value = c.run.cells.length; }
    else { $("seed").value = ""; $("seed").placeholder = "none"; $("cand").value = c.run ? c.run.cells.length : 1; }
    sync(); $("drawn").hidden = true; pick("");
  });
  $("free").onchange = () => {
    mode = $("free").checked ? "free" : "7";
    if (!$("seed").value) { $("seed").value = 7; $("cand").value = 10; }
    if (!$("free").checked) { $("seed").value = 7; $("cand").value = 10; }
    sync(); $("drawn").hidden = true; pick("");
  };
  $("seed").oninput = $("cand").oninput = sync;

  const outcome = (c) => {
    const o = c.outcome || "";
    if (c.task && o === "shipped") return ["good", `shipped: ${c.task}`];
    if (c.task) return ["good", `held back as too easy, later shipped with an honest label: ${c.task}`];
    if (o.startsWith("accepted")) return ["warn", `passed, but held back (${c.detail.split(";")[0]})`];
    return ["bad", `${o}${c.detail ? ": " + c.detail.split(" (even")[0] : ""}`];
  };
  $("draw").onclick = async () => {
    pick(""); const my = ++drawToken;
    let cards = [], note = "";
    if (mode === "simple") {
      cards = [{ cell: S.journey.cell, idea: S.journey.name, cls: "good", text: `accepted by every check (demo): ${S.journey.name}`, task: S.journey.name }];
      note = "The offline demo is built around one hand-made example, so its cell is fixed in the script, not drawn by a seed.";
    } else if (mode === "hand") {
      cards = RH.candidates.map((c) => { const [cls, text] = outcome(c); return { cell: c.cell, idea: (c.ideas || []).join(", "), cls, text, task: c.task }; });
      note = `This run (${RH.run}) was given a list of ${RH.cells.length} cells by us, with no seed.`;
    } else {
      const sd = +$("seed").value, n = +$("cand").value, d = (D.draws || {})[String(sd)];
      if (!d || !d[String(n)]) { $("drawn").hidden = false; $("cells").innerHTML = ""; $("drawnote").innerHTML = "The page can preview seeds 1 to 30 with 1 to 12 candidates. Any other seed works on the command line."; return; }
      const drawn = d[String(n)];
      const run = mode !== "free" ? (mode === "11" ? R11 : R7) : runs.find((r) => r.seed === sd && r.cells.length === n);
      if (run) {
        const order = run.cells, done = run.candidates.length;
        cards = order.map((cell, i) => {
          const c = run.candidates.find((x) => x.number === i + 1);
          if (!c) return { cell, idea: "", cls: "grey", text: `not needed: the run already had the ${run.tasks_wanted} accepted tasks it asked for after candidate ${done}` };
          const [cls, text] = outcome(c); return { cell, idea: (c.ideas || []).join(", "), cls, text, task: c.task };
        });
        const same = JSON.stringify(order) === JSON.stringify(drawn);
        note = `Seed ${sd} draws these ${n} cells in batches of up to 6, with no area and no shape twice in a batch. ` +
          (same ? `Our run ${run.run} tried them in this order.` : `Our run ${run.run} used <b>--adaptive</b>: a UCB1 bandit (learning from past runs) put the same ${n} cells in a new order, shown here.`);
      } else {
        cards = drawn.map((cell) => ({ cell, idea: "", cls: "grey", text: "no recorded run with this seed: run the command above to make tasks from it" }));
        note = `Seed ${sd} draws these ${n} cells (computed with the factory's own code). We have no saved run for this seed, so there is nothing to replay yet.`;
      }
    }
    $("drawn").hidden = false; $("drawnote").innerHTML = note; $("cells").innerHTML = "";
    $("drawn").scrollIntoView({ behavior: "smooth", block: "start" });
    for (const [i, c] of cards.entries()) {                         // the cells come out one by one
      await new Promise((r) => setTimeout(r, 260)); if (my !== drawToken) return;
      const [area, shape] = c.cell.split(" x ");
      const b = document.createElement(c.task ? "button" : "div");
      b.className = `cellcard ${c.cls}${c.task ? " pickable" : ""}`; if (c.task) { b.dataset.n = c.task; b.onclick = () => pick(c.task); }
      b.innerHTML = `<div class="cc-top"><span class="cc-n">#${i + 1}</span><span class="cc-cell">${esc(area)} × ${esc(shape)}</span></div>
        ${c.idea ? `<div class="cc-idea">idea: <code>${esc(c.idea)}</code></div>` : ""}<div class="cc-out">${esc(c.text)}</div>`;
      $("cells").appendChild(b);
    }
    const first = cards.find((c) => c.task && c.task === wanted) || cards.find((c) => c.task);   // the chosen example, by default
    if (first) pick(first.task);
  };
  sync();
  // an example card picks its run: the input is filled in, and the draw will select this task
  const choose = (n) => {
    let key = "";
    if (S.journey && n === S.journey.name) key = "simple";
    else for (const c of choices) if (c.run && c.run.candidates.some((x) => x.task === n)) key = c.key;
    const chip = key && document.querySelector(`.runchip[data-k="${key}"]`);
    if (chip) chip.click();
    wanted = n; pick(n);
  };
  const q = new URLSearchParams(location.search).get("draw");   // ?draw=7 | 11 | hand | simple
  if (q === "1") setTimeout(() => $("draw").click());           // ?task=X&draw=1: draw the run that made task X
  else if (q) { const c = document.querySelector(`.runchip[data-k="${CSS.escape(q)}"]`); if (c) { setTimeout(() => { c.click(); $("draw").click(); }); } }
  return choose;
}
let drawToken = 0;

(async function main() {
  try { D = await load(); } catch (e) { document.querySelector(".wlk").innerHTML = `<p>${esc(e.message)}</p>`; return; }
  FLOW = D.flow; PH = Object.fromEntries((D.phases || []).map((p) => [p.id, p])); MS = Object.fromEntries(D.methods.map((m) => [m.id, m]));
  document.getElementById("legend").innerHTML = (D.phases || []).map((p) => `<span><i style="background:${p.color}"></i>${esc(p.name)}</span>`).join("") + `<span><i style="background:var(--warn)"></i>↺ a step that needed a repair</span>`;
  const order = ["color-env-precedence", "max-occurrences-option-limit"];
  const tasks = [...D.tasks].sort((a, b) => ((order.indexOf(a.name) + 1) || 9) - ((order.indexOf(b.name) + 1) || 9));
  if (D.simple && D.simple.task) { tasks.unshift(D.simple.task); D.journeys[D.simple.task.name] = D.simple.journey; }
  document.getElementById("examples").innerHTML = tasks.map((t) => {
    const j = D.journeys[t.name] || {};
    const fixes = (j.stages || []).filter((s) => s.stage === "arbiter").length;
    return `<button class="ex" data-n="${esc(t.name)}"><div class="t">${esc(t.description)}</div>

      <div class="m">${j.simple ? `<span class="wpill good">simple example · no key</span>` : `<span class="wpill ${t.difficulty === "medium" ? "warn" : "grey"}">${esc(t.difficulty)}</span>`}<span>${esc(t.f2p)} tests</span>
      ${fixes ? `<span class="wpill warn">${fixes} repair${fixes > 1 ? "s" : ""} on the way</span>` : ""}${(j.manual_fixes || []).length ? `<span class="wpill">hand-fixed</span>` : ""}</div></button>`;
  }).join("");
  const pick = (n) => {
    name = n;
    document.querySelectorAll(".ex").forEach((b) => b.classList.toggle("on", b.dataset.n === n));
    document.querySelectorAll(".cellcard").forEach((b) => b.classList.toggle("on", b.dataset.n === n));
    for (const id of ["go"]) { const g = document.getElementById(id); g.disabled = !n; g.textContent = n ? `Make this task ▶  ${n}` : "Make this task ▶"; }
  };
  const choose = setupDraw(pick);
  document.querySelectorAll(".ex").forEach((b) => b.onclick = () => choose(b.dataset.n));
  choose(new URLSearchParams(location.search).get("task") || tasks[0].name);
  document.getElementById("go").onclick = start;
  document.getElementById("prev").onclick = () => go(idx - 1);
  document.getElementById("next").onclick = next;
  document.getElementById("auto").onchange = (e) => { if (!document.getElementById("walk").hidden) play(e.target.checked); };
  document.addEventListener("keydown", (e) => {
    if (document.getElementById("walk").hidden) return;
    if (e.key === "ArrowRight") next(); else if (e.key === "ArrowLeft") go(idx - 1);
    else if (e.key === "Escape") home(); else if (e.key === " ") { e.preventDefault(); play(!timer); }
  });
  const back = document.getElementById("backlink");
  back.href = window.BUNDLE ? "standalone.html" : STATIC ? "index.html" : "/";
  const q = new URLSearchParams(location.search);  // ?go=1 starts at once, ?step=N opens step N
  if (q.get("go") || q.get("step")) { start(); if (q.get("step")) go(+q.get("step") - 1); }
})();
