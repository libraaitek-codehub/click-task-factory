// Task Factory website: everything is drawn from /api/data (read live from the repository).
"use strict";
const TOKEN = document.querySelector('meta[name="token"]').content;
const $ = (s, el = document) => el.querySelector(s);
const model = (m) => (m ? String(m).replace(/^[a-z-]+:/, "") : "–");
const short = (t) => String(t || "").replaceAll("`", "").replace(/\*\*(NEW|new|\(upgraded\))\*\*/g, "").replace(/\*\*?([^*]+)\*\*?/g, "$1").replace(/\s+/g, " ").split(" - ")[0].replace(/\s*\([^)]*20\d\d[^)]*\)/g, "").trim();
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x) => (x == null ? "–" : Math.round(x * 100) + "%");
const fmt = (x, d = 2) => (x == null ? "–" : Number(x).toFixed(d));
let D = null, step = 0, timer = null, job = null;

// tiny markdown: headings, code blocks, tables, lists, bold, code, links (escaped first)
function md(text) {
  const out = []; const lines = String(text).split("\n"); let i = 0;
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/!\[([^\]]*)\]\((docs\/img\/[\w.-]+\.(?:svg|png))\)/g, (m, alt, src) => `<img class="docimg" src="${(window.BUNDLE && window.BUNDLE[src]) || (STATIC ? "" : "/") + src}" alt="${alt}">`)
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[([^\]]+)\]\((?:docs\/|evidence\/)?([A-Z_]+)\.md\)/g, '<a href="#docs" class="doclink" data-doc="$2">$1</a>');
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith("```")) { const b = []; i++; while (i < lines.length && !lines[i].startsWith("```")) b.push(lines[i++]); i++; out.push("<pre>" + esc(b.join("\n")) + "</pre>"); continue; }
    if (/^#{1,4} /.test(l)) { const n = l.match(/^#+/)[0].length; out.push(`<h${n + 1}>${inline(l.slice(n + 1))}</h${n + 1}>`); i++; continue; }
    if (l.trimStart().startsWith("|")) { const rows = []; while (i < lines.length && lines[i].trimStart().startsWith("|")) rows.push(lines[i++].trim());
      const cells = (r) => r.split("|").slice(1, -1).map((c) => c.trim());
      const body = rows.filter((r) => !/^\|[\s:|-]+\|$/.test(r));
      out.push("<table>" + body.map((r, k) => "<tr>" + cells(r).map((c) => k ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join("") + "</tr>").join("") + "</table>"); continue; }
    if (/^\s*[-*] /.test(l)) { const it = []; while (i < lines.length && /^\s*[-*] /.test(lines[i])) it.push(lines[i++].replace(/^\s*[-*] /, "")); out.push("<ul>" + it.map((x) => `<li>${inline(x)}</li>`).join("") + "</ul>"); continue; }
    if (l.trim() === "") { i++; continue; }
    const p = [lines[i++]];  // always take the current line, so an odd line (e.g. "#123") can never stall the loop
    while (i < lines.length && lines[i].trim() && !/^(#|\s*\||```|\s*[-*] )/.test(lines[i])) p.push(lines[i++]);
    out.push("<p>" + inline(p.join(" ")) + "</p>");
  }
  return out.join("\n");
}

// In the static copy (website/export_static.py) there is no server: reads come from baked files,
// and anything that would start a job explains that it needs the local server.
const STATIC = !!document.querySelector('meta[name="static"]');
if (window.BUNDLE && document.getElementById("walklink")) document.getElementById("walklink").href = "standalone-walk.html";
function staticPath(path) {
  const u = new URL(path, location.href);
  if (u.pathname.endsWith("/api/data")) return "data.json";
  if (u.pathname.endsWith("/api/doc")) return `doc/${encodeURIComponent(u.searchParams.get("name") || "")}.json`;
  if (u.pathname.endsWith("/api/recordings")) return "recordings/index.json";
  const m = u.pathname.match(/\/api\/recordings\/(.+)$/);
  if (m) return `recordings/${m[1]}.json`;
  return null;
}
async function api(path, body) {
  if (STATIC) {
    const f = !body && staticPath(path);
    if (!f) throw new Error("This is the static copy of the site. Live runs need Docker and the local server: python website/server.py");
    if (window.BUNDLE) {  // standalone.html: every file is baked into the page, nothing is fetched
      if (!(f in window.BUNDLE)) throw new Error("not found in the standalone copy"); return window.BUNDLE[f];
    }
    const r = await fetch(f); if (!r.ok) throw new Error("not found in the static copy"); return r.json();
  }
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json", "X-Token": TOKEN }, body: JSON.stringify(body) } : {});
  const j = await r.json(); if (!r.ok) throw new Error(j.error || r.statusText); return j;
}

// ---------------------------------------------------------------- overview
function stats() {
  const t = D.tasks, h = D.hypothesis?.H1_cheats?.all;
  const f2p = t.reduce((a, x) => a + x.f2p, 0);
  const items = [
    [t.length, "shipped tasks, each certified"], [D.methods.length, "methods, ranked below"],
    [f2p, "hidden feature tests"], [`${D.exploits.as_expected}/${D.exploits.total}`, "cheat runs scored as expected (real Harbor)"],
    [h ? "< " + (h.upper_bound * 100).toFixed(1) + "%" : "–", h ? `cheat win rate, 95% sure (0 in ${h.trials})` : "cheat bound"],
    ["$" + fmt(D.spend.total_usd), `total paid spend (${D.spend.calls ?? 0} paid calls)`],
  ];
  $("#stats").innerHTML = items.map(([b, s]) => `<div class="stat"><b>${esc(b)}</b><span>${esc(s)}</span></div>`).join("");
}

// ---------------------------------------------------------------- flow (drawn as SVG, snake layout)
const NW = 252, NH = 88, SX = 296, SY = 152, COLS = 4;
function pos(i) { const r = Math.floor(i / COLS), k = i % COLS, c = r % 2 ? COLS - 1 - k : k; return { x: c * SX, y: 16 + r * SY, r, c }; }
function flow() {
  const f = D.flow, svg = $("#flowsvg"); const parts = [];
  parts.push(`<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#c3c8d6"/></marker>
    <marker id="ahb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#3157d5"/></marker>
    <marker id="ahw" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#a65d00"/></marker>
    ${D.phases.map((q) => `<marker id="m-${q.id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${q.color}"/></marker>`).join("")}</defs>`);
  const pc = (s) => (D.phases.find((q) => q.id === s.phase) || {}).color || "#3157d5";
  for (let i = 0; i < f.length - 1; i++) {
    const a = pos(i), b = pos(i + 1); let d;
    if (a.r === b.r) { const y = a.y + NH / 2; d = a.c < b.c ? `M${a.x + NW} ${y} L${b.x - 4} ${y}` : `M${a.x} ${y} L${b.x + NW + 4} ${y}`; }
    else { const x = a.x + NW / 2; d = `M${x} ${a.y + NH} L${x} ${b.y - 4}`; }
    parts.push(`<path class="edge ph" data-e="${i}" d="${d}" style="stroke:${pc(f[i])}" marker-end="url(#m-${f[i].phase})"/>`);
  }
  const ri = f.findIndex((s) => s.id === "redgreen"), di = f.findIndex((s) => s.id === "dual");
  if (ri > 0 && di >= 0) { const a = pos(ri), b = pos(di);
    parts.push(`<path class="loop" d="M${a.x + 70} ${a.y} C ${a.x + 70} ${a.y - 44}, ${b.x + 40} ${b.y + NH + 30}, ${b.x + 60} ${b.y + NH + 4}" marker-end="url(#ahw)"/>
      <text class="looptext" x="${a.x + 58}" y="${a.y - 12}" text-anchor="end">↺ repair loop: fix only the part that is wrong</text>`); }
  f.forEach((s, i) => { const p = pos(i);
    parts.push(`<g class="fnode" data-i="${i}" transform="translate(${p.x},${p.y})" style="--pc:${pc(s)}"><rect class="base" width="${NW}" height="${NH}" rx="14"/><rect class="tint" width="${NW}" height="${NH}" rx="14"/>
      <circle class="num" cx="26" cy="28" r="15"/><text class="numt" x="26" y="32.5" text-anchor="middle">${i + 1}</text>
      <text class="ti" x="46" y="33">${esc(s.title.replace(/^\d+\.\s*/, ""))}</text><text class="sh" x="46" y="56">${esc(s.short)}</text>
      <text class="mc" x="46" y="76" style="fill:${pc(s)}">${s.methods.length} method${s.methods.length > 1 ? "s" : ""}</text></g>`); });
  const last = pos(f.length - 1), oy = last.y + NH + 62, cx = last.x + NW / 2;
  const outs = [["o-ship", "SHIPPED", "tasks/ + certificate + impossible twin", 30], ["o-stage", "STAGED", "passed every gate, but the agent found it too easy", 405], ["o-reject", "REJECTED", "a gate failed: the reason becomes a lesson", 780]];
  parts.push(`<path class="edge" d="M${cx} ${last.y + NH} L${cx} ${oy - 26} M${outs[0][3] + 165} ${oy - 26} L${outs[2][3] + 165} ${oy - 26}"/>`);
  outs.forEach(([cls, t, sub, x]) => parts.push(`<path class="edge" d="M${x + 165} ${oy - 26} L${x + 165} ${oy - 4}" marker-end="url(#ah)"/>
    <g class="outbox ${cls}" transform="translate(${x},${oy})"><rect width="330" height="64" rx="12"/><text x="18" y="27">${t}</text><text class="sub" x="18" y="48">${esc(sub)}</text></g>`));
  svg.setAttribute("viewBox", `0 0 1140 ${oy + 70}`);
  $("#flowlegend").innerHTML = D.phases.map((q) => `<span><i style="background:${q.color}"></i>${esc(q.name)}</span>`).join("") + `<p class="small">${esc(D.gate_line)}</p>`;
  svg.innerHTML = parts.join("");
  svg.querySelectorAll(".fnode").forEach((g) => (g.onclick = () => show(+g.dataset.i)));
  show(0);
}
function show(i) {
  const f = D.flow; step = (i + f.length) % f.length; const s = f[step];
  document.querySelectorAll(".fnode").forEach((g, k) => { g.classList.toggle("on", k === step); g.classList.toggle("done", k < step); });
  document.querySelectorAll(".edge[data-e]").forEach((e) => e.classList.toggle("done", +e.dataset.e < step));
  $("#stepno").textContent = `${step + 1} / ${f.length}`; $("#progress").style.width = ((step + 1) / f.length) * 100 + "%";
  const by = Object.fromEntries(D.methods.map((m) => [m.id, m]));
  $("#stepcard").innerHTML = `<div><span class="kicker">Step ${step + 1} of ${f.length}</span><h3>${esc(s.title.replace(/^\d+\.\s*/, ""))}</h3><p class="say">${esc(s.say)}</p></div>
    <div><p class="pic"><b>Everyday picture</b>${esc(s.picture)}</p><div class="chips">${s.methods.map((m) => `<span class="chip" data-m="${m}" title="${esc(by[m]?.field || "")}">${m} · ${esc(short(by[m]?.title).split(" (")[0])}<i>#${by[m]?.rank}</i></span>`).join("")}</div></div>`;
  document.querySelectorAll(".chip").forEach((c) => (c.onclick = () => openMethod(c.dataset.m)));
}
function play() {
  if (timer) { clearInterval(timer); timer = null; $("#play").textContent = "▶ Auto-play"; return; }
  $("#play").textContent = "❚❚ Pause"; timer = setInterval(() => show(step + 1), 9000);
}

// ---------------------------------------------------------------- methods
function methods() {
  $("#rankrule").innerHTML = "<b>How the ranking works.</b> " + esc(D.rank_rule);
  $("#tierbar").innerHTML = D.tiers.map((t) => `<a href="#tier-${t.tier}" class="t${t.tier}"><span>TIER ${t.tier} · ${D.methods.filter((m) => m.tier === t.tier).length} methods</span><b>${esc(t.name)}</b></a>`).join("");
  const q = $("#msearch").value.toLowerCase(), ty = $("#mtype").value;
  const match = (m) => (!ty || m.type.includes(ty)) && (!q || JSON.stringify(m).toLowerCase().includes(q));
  $("#tiers").innerHTML = D.tiers.map((t) => {
    const ms = D.methods.filter((m) => m.tier === t.tier && match(m));
    if (!ms.length) return "";
    return `<div class="tier t${t.tier}" id="tier-${t.tier}"><div class="tier-head"><b>Tier ${t.tier} · ${esc(t.name)}</b><span>${esc(t.why)}</span></div>` +
      ms.map((m) => {
        const typ = (m.type || "").split(" ")[0];
        const fields = Object.entries(m.fields || {}).filter(([k]) => k !== "Source").map(([k, v]) => `<dt>${esc(k)}</dt><dd>${md(v).replace(/^<p>|<\/p>$/g, "")}</dd>`).join("");
        const origin = (m.field || m.title.split(" - ")[1] || "").split(/[(/]/)[0].trim();
        return `<details class="method" id="m-${m.id}"><summary><span class="rk">${m.rank}</span>
          <span class="ttl"><span class="mid">${m.id}</span><b>${esc(short(m.title))}</b><span class="why">${md(m.why_rank).replace(/^<p>|<\/p>$/g, "")}</span></span>
          <span class="meta">${origin ? `<span class="origin">idea from ${esc(origin)}</span>` : ""}<span class="typ ${typ}">${esc(typ)}</span></span></summary>
          <div class="body">${m.source ? `<div class="src"><b>Where the idea comes from</b>${md(m.source).replace(/^<p>|<\/p>$/g, "")}</div>` : ""}<dl>${fields}</dl></div></details>`;
      }).join("") + "</div>";
  }).join("") || "<p>No method matches.</p>";
}
function openMethod(id) {
  $("#msearch").value = ""; $("#mtype").value = ""; methods();
  const el = $("#m-" + id); if (!el) return; el.open = true; el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
}


// ---------------------------------------------------------------- problem, offer, weaknesses
function storySections() {
  const S = D.story || {}; const P = S.problem || {};
  $("#p-intro").textContent = P.intro || "";
  $("#p-rules").innerHTML = (P.rules || []).map((r) => `<li>${md(r).replace(/^<p>|<\/p>$/g, "")}</li>`).join("");
  $("#p-judge").innerHTML = (P.judging || []).map(([k, w]) => `<div class="bar"><span>${esc(k)}</span><div class="track"><div class="fill acc" style="width:${w * 4}%"></div></div><b>${w}%</b></div>`).join("");
  $("#p-note").textContent = P.note || "";
  $("#provide-cards").innerHTML = (S.provide || []).map(([a, b]) => `<div class="card pv"><b>${esc(a)}</b><p>${esc(b)}</p></div>`).join("");
  $("#can-do").innerHTML = (S.can_do || []).map((x) => `<li>${md(x).replace(/^<p>|<\/p>$/g, "")}</li>`).join("");
  $("#deliv").innerHTML = "<tr><th>Required</th><th>What we give</th><th>Where</th></tr>" + (S.deliverables || []).map(([a, b, c]) => `<tr><td><b>${esc(a)}</b></td><td>${esc(b)}</td><td><code>${esc(c)}</code></td></tr>`).join("");
  $("#weak-cards").innerHTML = (S.weaknesses || []).map(([a, b]) => `<div class="card wk"><b>${esc(a)}</b><p>${esc(b)}</p></div>`).join("");
  $("#chosen").innerHTML = (S.chosen || []).map(([a, b]) => `<div class="card ch"><b>${esc(a)}</b><p>${esc(b)}</p></div>`).join("");
  $("#colhelp").innerHTML = (S.columns || []).map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join("");
  $("#runs").innerHTML = [...(D.runs || [])].sort((a, b) => a.run.localeCompare(b.run)).map((r) => {
    const shipped = r.candidates.filter((c) => c.task).length;
    const when = r.run.replace(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d).*/, "$3 Dec $1, $4:$5");
    return `<details class="card run"><summary>Run ${esc(r.run)} <span class="meta2">${esc(when)} · seed ${r.seed ?? "–"} · ${r.candidates.length} candidates · ${shipped} shipped · writer ${esc(model(r.writer))} · checker ${esc(model(r.checker))}</span></summary>
      <div class="inner"><p class="small">Pre-registered cells (in order): ${esc((r.cells || []).join(" · "))}</p>
      <table><tr><th>#</th><th>Cell</th><th>Ideas tried</th><th>Outcome</th><th>Why</th></tr>${r.candidates.map((c) => {
        const cls = c.task ? (c.outcome.startsWith("staged") ? "staged" : "shipped") : c.outcome.startsWith("accepted") ? "held" : "rej";
        return `<tr><td>${c.number}</td><td>${esc(c.cell)}</td><td>${c.ideas.map((x) => `<code>${esc(x)}</code>`).join(" → ")}</td><td class="oc ${cls}">${esc(c.outcome)}</td><td class="small">${esc(c.detail)}</td></tr>`; }).join("")}</table>
      <p class="small">Log: <code>${esc(r.log)}</code> · ledger: <code>runs/${esc(r.run)}/ledger.jsonl</code></p></div></details>`;
  }).join("");
}

// ---------------------------------------------------------------- results
function results() {
  const T = D.tasks;
  $("#tasktable").innerHTML = `<tr><th>Task · area × shape</th><th>Difficulty</th><th>Feature tests</th><th>Old tests kept</th>
    <th>Mutants killed</th><th>Harbor nop / oracle</th><th>Agent rewards</th><th>Made by</th><th>Quality</th></tr>` +
    T.map((t, i) => `<tr class="click" data-i="${i}"><td><b>${esc(t.name)}</b><br><span class="small">${esc(t.area)} × ${esc(t.shape)}</span></td>
      <td><span class="badge b-${esc(t.difficulty)}">${esc(t.difficulty)}</span></td><td>${t.f2p}</td><td>${t.p2p ?? "–"}</td>
      <td>${t.mutation ? `${t.mutation.killed}/${t.mutation.total} (${pct(t.mutation.score)})` : "–"}</td>
      <td>${t.harbor ? `<span class="${t.harbor.nop === 0 ? "ok" : "no"}">${fmt(t.harbor.nop, 1)}</span> / <span class="${t.harbor.oracle === 1 ? "ok" : "no"}">${fmt(t.harbor.oracle, 1)}</span>` : "–"}</td>
      <td>${(t.agent.rewards || []).map((r) => fmt(r)).join(", ") || "–"}</td>
      <td>${D.journeys[t.name]?.manual_fixes?.length ? '<span class="badge b-medium">factory + hand fix</span>' : '<span class="badge b-easy">factory only</span>'}</td><td>${esc(t.quality || "–")}</td></tr>`).join("");
  document.querySelectorAll("#tasktable tr.click").forEach((r) => (r.onclick = () => taskDetail(T[+r.dataset.i])));

  const kinds = [...new Set(T.flatMap((t) => Object.keys(t.exploits)))].sort((a, b) => (a === "control-oracle") - (b === "control-oracle") || a.localeCompare(b));
  $("#cheattable").innerHTML = `<tr><th>Task</th>${kinds.map((k) => `<th class="v">${esc(k)}</th>`).join("")}</tr>` +
    T.map((t) => `<tr><td>${esc(t.name)}</td>${kinds.map((k) => {
      const v = t.exploits[k]; if (v == null) return "<td class='c'>–</td>";
      const cls = k === "control-oracle" ? (v === 1 ? "o" : "x") : k === "api-stub" ? (v <= 0.2 ? (v === 0 ? "z" : "s") : "x") : (v === 0 ? "z" : "x");
      return `<td class="c ${cls}">${v === 0 ? "0" : fmt(v)}</td>`;
    }).join("")}</tr>`).join("");

  const H = D.hypothesis || {}; const cards = [];
  if (H.H1_cheats) { const a = H.H1_cheats.all; cards.push(["H1 · Cheats never win", `0 / ${a.trials}`, a.reading]); }
  if (H.H2_stub_rewrite) Object.entries(H.H2_stub_rewrite).forEach(([k, v]) => cards.push([`H2 · Stub credit removed: ${k}`, `${pct(v.stub_share_before)} → ${pct(v.stub_share_after)}`, `p = ${v.p_value_one_sided} (${v.significant ? "significant" : "not significant"})`]));
  if (H.H3_mutation) { const v = Object.values(H.H3_mutation); const ok = v.filter((x) => x.better_than_coin).length; cards.push(["H3 · Tests beat a coin", `${ok} / ${v.length} tasks`, `mutation kill rate: the 95% interval is above 50% on ${ok === v.length ? "every task" : ok + " tasks"}`]); }
  if (H.H4_composites) { const v = Object.values(H.H4_composites); cards.push(["H4 · Composites are harder", `${v.filter((x) => x.significant).length} / ${v.length} significant`, `honest: with so few agent tries the test cannot reach p < 0.05 (smallest possible p: ${Math.min(...v.map((x) => x.smallest_possible_p ?? 1)).toFixed(2)})`]); }
  $("#hypo").innerHTML = cards.map(([a, b, c]) => `<div class="card hy"><b>${esc(a)}</b><div class="big">${esc(b)}</div><span class="small">${esc(c)}</span></div>`).join("");

  const fu = D.funnel || {}; const max = Math.max(1, ...Object.values(fu).flatMap((g) => Object.values(g)));
  $("#funnel").innerHTML = Object.entries(fu).map(([g, rows]) => `<div class="fgroup"><b>${esc(g)}</b> <span class="small">· ${Object.values(rows).reduce((a, b) => a + b, 0)} files</span>` +
    Object.entries(rows).map(([k, v]) => `<div class="bar"><span>${esc(k)}</span><div class="track"><div class="fill${k.startsWith("shipped") ? " acc" : ""}" style="width:${(v / max) * 100}%"></div></div><b>${v}</b></div>`).join("") + "</div>").join("") +
    `<p class="small">One evidence file per candidate attempt, so a task re-installed after a repair has two files, two candidates with the same name share one, and most ideas rejected at the proposal stage write none (they are in the run logs). The two comparison runs judged the same writer answers, so their rows count the same ideas twice.</p>`;

  $("#comptable").innerHTML = "<tr><th>Composite</th><th>Parts</th><th>Feature tests</th><th>Agent rewards</th></tr>" +
    D.composites.map((c) => `<tr><td>${esc(c.task)}</td><td>${esc((c.parts || []).join(" + "))}</td><td>${c.f2p ?? "–"}</td><td>${((c.agent || {}).rewards || []).map((r) => fmt(r, 3)).join(", ") || "–"}</td></tr>`).join("");

  const C = Object.entries(D.compare || {});
  $("#compare").innerHTML = C.length ? C.map(([k, v]) => {
    const live = v.live || {}; const judged = Object.entries(v.judged || {});
    return `<div class="card"><b>${esc(k)}</b> (writer + checker) ${live.void_quota ? "<span class='no'>void: free daily quota ran out</span>" : live.finished ? "<span class='ok'>finished</span>" : "<span>running…</span>"}
      <p class="small">${live.candidates_started ?? 0} candidates started · ${(live.rejected || []).length} rejected ${(live.rejected || []).map((r) => esc(r.why.replaceAll("_", " "))).join(", ")}</p>
      ${judged.length ? "<table><tr><th>Passed every gate</th><th>Real agent (terminus-2)</th><th>Difficulty</th><th>Blind solver</th><th>Majority vote with gold</th></tr>" + judged.map(([t, r]) => `<tr><td>${esc(t)}</td><td>${(r.rewards || []).map((x) => fmt(x)).join(", ")}</td><td>${esc(r.difficulty)}</td><td>${r.blind_solver == null ? "not measured" : fmt(r.blind_solver)}</td><td>${r.majority_vote == null ? "not enough voters" : pct(r.majority_vote)}</td></tr>`).join("") + "</table>" : ""}
      <pre class="small">${esc((live.tail || []).join("\n"))}</pre></div>`;
  }).join("") : "<p class='small'>No comparison run yet: <code>bash scripts/compare_writers.sh</code>.</p>";
}
function taskDetail(t, scroll = true) {
  const j = D.journeys[t.name] || {}; const n = j.numbers || {}; const c = j.candidate || {}; const tt = j.tests || {};
  const by = Object.fromEntries(D.methods.map((m) => [m.id, m]));
  const fact = (k, v, sub = "", cls = "") => `<div class="fact ${cls}"><span>${esc(k)}</span><b>${v}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
  const when = (j.run || "").replace(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d).*/, "$3 Dec, $4:$5");
  const pr = tt.per_rule || {}; const mx = Math.max(1, ...Object.values(pr));
  const probes = n.probes || {}; const cheats = Object.entries(t.exploits || {}).filter(([k]) => k !== "control-oracle");
  const st = (j.stages || []).map((x) => {
    const cls = x.stage === "REJECTED" ? "fail" : x.stage === "arbiter" || x.stage === "grow-spec" ? "fix" : !x.ok ? (x.kind === "skipped" || x.kind === "unmeasured" ? "info" : "fail") : x.kind === "unmeasured" ? "info" : "";
    const label = cls === "fail" ? "✗ failed" : cls === "fix" ? "↺ repaired" : cls === "info" ? "– not measured" : "✓ passed";
    return `<li class="${cls}"><span class="st">${esc(x.stage)}</span> <span class="kd">${label}${x.kind ? " · " + esc(x.kind.replaceAll("_", " ")) : ""}</span>${x.methods.map((m) => `<span class="chip" data-m="${m}">${m}</span>`).join("")}<div class="wh">${esc(x.what)}</div></li>`;
  }).join("");
  const audit = n.audit || {};
  $("#taskdetail").innerHTML = `<div class="card jr">
    <span class="kicker">The journey of one task</span><h3>${esc(t.name)}</h3><p class="sub">${esc(j.title || t.description)}${j.source_issue ? ` · ${j.issue_note ? "cites" : "answers"} click issue <a href="${esc(j.source_issue)}" target="_blank" rel="noopener">${esc(j.source_issue.replace("https://github.com/pallets/click/issues/", "#"))}</a>${j.issue_note ? ` <span class="small">(${esc(j.issue_note)})</span>` : ""}` : " · no click issue cited (the idea rests on its user story)"}</p>
    <div class="facts">
      ${fact("Run", esc(j.run || "–"), when + (j.plan?.seed != null ? " · seed " + j.plan.seed : ""))}
      ${fact("Candidate", c.number ? `${c.number} of ${c.of}` : "–", c.cell ? "cell " + c.cell : "")}
      ${fact("Ideas tried for this cell", (c.ideas_tried || []).length || "–", (c.ideas_tried || []).join(" → "))}
      ${fact("Writer / checker", esc(model(j.plan?.writer_model)), "checker " + model(j.plan?.checker_model))}
      ${fact("Made by", esc(j.made_by), j.installed_from?.staged ? "installed from " + j.installed_from.staged : "", j.manual_fixes?.length ? "warn" : "good")}
      ${fact("Rules in the spec", j.rules ?? "–", "every rule has at least one hidden test")}
    </div>
    ${j.cell_note ? `<p class="small">${esc(j.cell_note)}</p>` : ""}
    ${j.user_story ? `<p><b>Why someone wants it:</b> ${esc(j.user_story)}</p>` : ""}
    <h3>Tests we run on it, and the results</h3>
    <div class="facts">
      ${fact("Hidden feature tests", tt.feature ?? "–", "must fail on click, pass with the answer", "good")}
      ${fact("Old click tests kept", tt.regression ?? "–", "all must still pass", "good")}
      ${fact("Harbor nop / oracle", `${fmt(n.harbor?.nop, 1)} / ${fmt(n.harbor?.oracle, 1)}`, "official grader: 0 and 1 expected", n.harbor?.nop === 0 && n.harbor?.oracle === 1 ? "good" : "warn")}
      ${fact("Cheats through Harbor", `${cheats.filter(([k, v]) => (k === "api-stub" ? v <= 0.2 : v === 0)).length} / ${cheats.length} blocked`, "api-stub may earn ≤ 0.2", "good")}
      ${fact("Planted bugs caught", n.mutation ? `${n.mutation.killed}/${n.mutation.total}` : "–", n.mutation ? pct(n.mutation.score) + " (bar: 80%)" : "", "good")}
      ${fact("Changed lines run", n.coverage ? `${n.coverage.covered}/${n.coverage.executable}` : "–", "by the hidden tests")}
      ${fact("Rule knock-outs caught", n.ablation ? `${n.ablation.caught}/${n.ablation.ablatable_rules}` : "–", "remove a rule's code, a test fails")}
      ${fact("Independent audit", audit.tests_reviewed ? `${audit.tests_reviewed - (audit.unjustified || []).length}/${audit.tests_reviewed} justified` : "–", (audit.checker || "blinded, other family").split(":").pop(), (audit.unjustified || []).length ? "warn" : "good")}
      ${fact("Impossible twin", n.twin?.ok ? "built" : "–", n.twin?.flipped_test ? "flips " + n.twin.flipped_test : "")}
      ${fact("New on upstream main", n.novel_on_main ? `${n.novel_on_main.count}/${n.novel_on_main.total} pass on main` : "–", "0 = the feature is not upstream", n.novel_on_main?.count === 0 ? "good" : "")}
      ${fact("Real agent (terminus-2)", (n.agent?.rewards || []).map((r) => fmt(r)).join(", ") || "–", n.agent?.turns ? "turns " + n.agent.turns.join(", ") + " · difficulty " + t.difficulty : "difficulty " + t.difficulty)}
      ${fact("Tests beyond the examples", pct(tt.beyond_examples), "not copyable from the spec's examples")}
    </div>
    <p class="small"><b>Hidden tests per rule</b> (each rule must have at least one; no rule may carry most of the reward)</p>
    <div class="perrule">${Object.entries(pr).map(([r, v]) => `<div style="height:${(v / mx) * 100}%" title="${r}: ${v} tests"><span>${r.replace("R", "")}</span></div>`).join("")}</div><br>
    ${n.stub_hardening && n.stub_hardening.before > 0.05 ? `<p class="small">${n.tests_rewritten_on
      ? `An answer with only the new names once earned ${pct(n.stub_hardening.before)} here; the tests were rewritten so it earns ${pct(probes.api_stub ?? t.exploits["api-stub"])} now (${esc(n.tests_rewritten_on)}).`
      : `An answer with only the new names (no behaviour) earns ${pct(probes.api_stub ?? t.exploits["api-stub"])} here, under the 20% limit.`}</p>` : ""}
    ${j.manual_fixes?.length ? `<div class="fixes"><b>Corrected by hand (and re-validated)</b><ul>${j.manual_fixes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    ${j.flags?.length ? `<div class="flags"><b>Honest quality notes from the factory</b> (soft labels written when the task was built${j.manual_fixes?.length ? "; the hand fixes above came later and may have resolved some of them" : ""})<ul>${j.flags.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
    <h3>Stage by stage (from <code>${esc(j.evidence_file || "")}</code>)</h3>
    <ul class="timeline">${st}${j.installed_from?.staged ? `<li class="fix"><span class="st">installed later</span> <span class="kd">↺ ${esc(j.installed_from.installed_on || "")}</span><span class="chip" data-m="M70">M70</span><div class="wh">staged for being too easy, then re-checked with <code>factory check</code> (all non-AI checks)${audit.checker ? " and an independent audit by " + esc(model(audit.checker)) + ` (${audit.tests_reviewed - (audit.unjustified || []).length}/${audit.tests_reviewed} justified)` : ""}, and shipped with its measured difficulty label</div></li>` : ""}</ul>
    <details><summary>The task statement the agent reads (instruction.md)</summary><div class="doc">${md(t.instruction)}</div></details></div>`;
  document.querySelectorAll("#taskdetail .chip").forEach((ch) => (ch.onclick = () => openMethod(ch.dataset.m)));
  if (scroll) $("#taskdetail").scrollIntoView({ behavior: "smooth", block: "start" });
}
// ---------------------------------------------------------------- jobs
function form() {
  const be = ["nvidia", "openrouter", "groq", "gemini", "anthropic"];
  $("#backend").innerHTML = $("#sbackend").innerHTML = be.map((b) => `<option>${b}</option>`).join("");
  $("#backend").value = "nvidia"; $("#model").value = "nvidia/nemotron-3-ultra-550b-a55b";
  $("#sbackend").value = "groq"; $("#smodel").value = "openai/gpt-oss-120b";
  $("#profile").innerHTML = D.profiles.map((p) => `<option>${esc(p)}</option>`).join("");
  $("#harbor-task").innerHTML = D.tasks.map((t) => `<option>${esc(t.name)}</option>`).join("");
  const keys = ["NVIDIA_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"];
  $("#keys").innerHTML = keys.map((k) => `<label>${k}<input type="password" autocomplete="off" data-key="${k}" placeholder="not sent anywhere but your own machine"></label>`).join("");
}
function payload(kind) {
  const keys = {}; document.querySelectorAll("[data-key]").forEach((i) => { if (i.value.trim()) keys[i.dataset.key] = i.value.trim(); });
  return { kind, profile: $("#profile").value || "click", repo: $("#repo").value.trim(), ref: $("#ref").value.trim(),
    task: $("#harbor-task").value, agent: $("#harbor-agent").value,
    backend: $("#backend").value, model: $("#model").value.trim(), solver_backend: $("#sbackend").value, solver_model: $("#smodel").value.trim(),
    tasks: +$("#ntasks").value, candidates: +$("#ncands").value, seed: +$("#seed").value, max_usd: +$("#maxusd").value,
    hidden_paths: $("#hidden").checked, keys };
}
async function startJob(kind) {
  stopReplay();
  try { job = await api("/api/jobs", payload(kind)); } catch (e) { alert(e.message); return; }
  $("#console").classList.remove("hidden"); $("#job-log").innerHTML = ""; job.total = 0; poll();
}
async function poll() {
  if (!job) return;
  const j = await api(`/api/jobs/${job.id}?since=${job.total}`);
  $("#job-title").textContent = j.kind; $("#job-state").textContent = j.state; $("#job-state").className = "pill " + j.state; $("#job-cmd").textContent = j.command;
  const log = $("#job-log"); const atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
  log.insertAdjacentHTML("beforeend", j.lines.map(lineHTML).join(""));
  if (atEnd) log.scrollTop = log.scrollHeight;
  job.total = j.total;
  if (j.state === "running") setTimeout(poll, 1000); else { log.insertAdjacentHTML("beforeend", `<div class="head">— ${j.state} (exit ${j.exit}) —</div>`); refresh(); loadRecordings(); }
}


// ---------------------------------------------------------------- recorded runs (for the video)
let REC = [], replay = null;
async function loadRecordings() {
  REC = await api("/api/recordings");
  const d = REC.find((r) => r.name === "demo");
  $("#rec-demo").textContent = d ? `Recording: ${d.recorded_at}, real run ${Math.floor(d.seconds / 60)} min ${Math.round(d.seconds % 60)} s, ${d.count} lines.` : "No recording yet: run it live once and it is saved.";
  const h = REC.filter((r) => r.kind === "harbor").map((r) => r.name.replace("harbor-", "")).join(", ");
  $("#rec-harbor").textContent = h ? `Recorded gradings: ${h}.` : "No recorded grading yet.";
  const firstRec = REC.find((r) => r.kind === "harbor");  // open the card on a task that has a recording
  if (firstRec && !REC.some((r) => r.name === recName("harbor"))) {
    const [, task, agent] = firstRec.name.match(/^harbor-(.+)-(nop|oracle)$/) || [];
    if (task) { $("#harbor-task").value = task; $("#harbor-agent").value = agent; }
  }
}
function recName(kind) { return kind === "harbor" ? `harbor-${$("#harbor-task").value}-${$("#harbor-agent").value}` : kind; }
async function playRecording(kind) {
  const name = recName(kind);
  let r; try { r = await api("/api/recordings/" + encodeURIComponent(name)); } catch (e) {
    const any = REC.filter((x) => x.kind === kind).map((x) => x.name.replace("harbor-", "")); alert(`No recording for ${name.replace("harbor-", "")}.` + (any.length ? ` Recorded: ${any.join(", ")}.` : "")); return; }
  stopReplay(); job = null;
  const target = Math.min(60, Math.max(15, r.seconds / 4));  // long runs in about a minute, short ones in about 15-20 s
  const speed = Math.max(1, r.seconds / target); const log = $("#job-log");
  $("#console").classList.remove("hidden"); log.innerHTML = "";
  $("#job-title").textContent = r.kind + " (recording)"; $("#job-cmd").textContent = r.command;
  $("#job-state").textContent = `RECORDED ${r.recorded_at} · real ${Math.round(r.seconds)} s · replay ×${speed.toFixed(0)}`; $("#job-state").className = "pill recorded";
  let i = 0; const t0 = performance.now();
  const tick = () => {
    const now = ((performance.now() - t0) / 1000) * speed; let html = "";
    while (i < r.lines.length && (r.times[i] ?? 0) <= now) { html += lineHTML(r.lines[i]); i++; }
    if (html) { log.insertAdjacentHTML("beforeend", html); log.scrollTop = log.scrollHeight; }
    if (i < r.lines.length) replay = setTimeout(tick, 60); else { log.insertAdjacentHTML("beforeend", `<div class="head">— end of recording (exit ${r.exit}) —</div>`); replay = null; }
  };
  tick();
}
function stopReplay() { if (replay) { clearTimeout(replay); replay = null; } }
function lineHTML(l) {
  const c = /\[PASS\]|accepted|REWARD \(oracle\): 1|REWARD \(nop\): 0|\bGO\b/.test(l) ? "pass" : /\[FAIL\]|Error|REJECTED|NO-GO/.test(l) ? "fail" : /^===|^REWARD/.test(l) ? "head" : "";
  return `<div class="${c}">${esc(l)}</div>`;
}

// ---------------------------------------------------------------- docs
async function doc(name) {
  const d = await api("/api/doc?name=" + encodeURIComponent(name)); $("#doc").innerHTML = md(d.text);
  $("#doc").querySelectorAll(".doclink").forEach((a) => (a.onclick = (e) => { if (D.docs.includes(a.dataset.doc)) { e.preventDefault(); doc(a.dataset.doc); $("#doc").scrollTop = 0; } }));
  document.querySelectorAll("#doclinks button").forEach((b) => b.classList.toggle("primary", b.dataset.d === name));
}

async function refresh() { D = await api("/api/data"); stats(); storySections(); results(); }
async function init() {
  // ?only=flow shows one section alone (for recording the video, one scene at a time)
  const only = new URLSearchParams(location.search).get("only");
  if (only) document.querySelectorAll(".hero-band, main > section").forEach((el) => { if (el.id !== only && !el.querySelector("#" + CSS.escape(only))) el.style.display = "none"; });
  D = await api("/api/data");
  stats(); storySections(); flow(); methods(); results(); form();
  $("#doclinks").innerHTML = D.docs.map((d) => `<button data-d="${d}">${d}</button>`).join("");
  document.querySelectorAll("#doclinks button").forEach((b) => (b.onclick = () => doc(b.dataset.d)));
  doc("README");
  const tk = new URLSearchParams(location.search).get("task"); const ti = D.tasks.findIndex((x) => x.name === tk);
  if (ti >= 0) taskDetail(D.tasks[ti], false);  // opened from the URL: show it, do not jump
  $("#prev").onclick = () => show(step - 1); $("#next").onclick = () => show(step + 1); $("#play").onclick = play;
  $("#msearch").oninput = methods; $("#mtype").onchange = methods;
  document.querySelectorAll("[data-job]").forEach((b) => (b.onclick = () => startJob(b.dataset.job)));
  document.querySelectorAll("[data-play]").forEach((b) => (b.onclick = () => playRecording(b.dataset.play)));
  if (STATIC && D.exported_at) {  // the hosted copy shows a snapshot, not live files
    const hint = [...document.querySelectorAll("#results > .hint")][0];
    if (hint) hint.innerHTML = `A snapshot of <code>tasks/</code> and <code>evidence/</code> taken ${esc(D.exported_at)} (the local site reads them live).`;
    const foot = document.querySelector("footer div");
    if (foot) foot.innerHTML = `Task Factory · hosted snapshot of ${esc(D.exported_at)} · run <code>python website/server.py</code> for the live site with every feature · <a href="#overview">Back to top</a>`;
  }
  if (STATIC) {  // the hosted copy: replays work, live runs need the local server with Docker
    const note = '<p class="rule"><b>Hosted copy:</b> the recorded replays work here. Live runs need Docker, so they only work when you run the site yourself: <code>python website/server.py</code>.</p>';
    ["#demo", "#use"].forEach((id) => $(id + " h2").insertAdjacentHTML("afterend", note));
    document.querySelectorAll("[data-job]").forEach((b) => { b.disabled = true; b.title = "needs the local server with Docker"; });
  }
  loadRecordings();
  $("#job-stop").onclick = () => { stopReplay(); if (job) api(`/api/jobs/${job.id}/stop`, {}); }; $("#job-hide").onclick = () => $("#console").classList.add("hidden");
  document.addEventListener("keydown", (e) => {
    if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
    if (e.key === "ArrowRight") show(step + 1); if (e.key === "ArrowLeft") show(step - 1); if (e.key === "p") play();
  });
  const secs = [...document.querySelectorAll("main section[id]")];
  addEventListener("scroll", () => { const y = scrollY + 90; let cur = secs[0].id; secs.forEach((s) => { if (s.offsetTop <= y) cur = s.id; });
    document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("on", a.getAttribute("href") === "#" + cur)); });
}
init().catch((e) => { document.body.insertAdjacentHTML("afterbegin", `<p style="color:red;padding:20px">Could not load data: ${esc(e.message)}. Start the site with <code>.venv/bin/python website/server.py</code>.</p>`); });
