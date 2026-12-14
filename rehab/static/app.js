// NeuroSense Graph front end: reports -> safety check -> webcam baseline -> plan with evidence paths.
// Camera work runs in the browser (MediaPipe Tasks); only the numbers are sent to the server, never video.
import { FilesetResolver, FaceLandmarker, HandLandmarker } from "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";

const $ = (s) => document.querySelector(s);
const state = { pid: "demo", baseline: {}, answers: {}, face: null, hand: null, stream: null };
const api = async (path, opts = {}) => {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const say = (t) => { $("#prompt").textContent = t; try { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(t)); } catch {} };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- steps ----------
function go(n) {
  document.querySelectorAll(".step").forEach((s) => s.classList.toggle("on", s.id === `step${n}`));
  document.querySelectorAll(".steps button").forEach((b) => b.classList.toggle("on", b.dataset.step == n));
}
document.querySelectorAll(".steps button").forEach((b) => (b.onclick = () => go(b.dataset.step)));

// ---------- 1 reports ----------
async function loadPatients() {
  const ps = await api("/api/patients");
  $("#patient").innerHTML = ps.map((p) => `<option value="${p.id}">${esc(p.label)} · ${p.reports} reports</option>`).join("");
  $("#patient").value = state.pid;
  await showReports();
}
async function showReports() {
  state.pid = $("#patient").value;
  const d = await api(`/api/patients/${state.pid}`);
  $("#reports").innerHTML = d.reports.map((r) => `<div class="report"><h4>${esc(r.name)}</h4>
    <div class="day">day ${r.day ?? 0} · ${esc(r.kind || "")}</div><div>${esc(r.text)}</div></div>`).join("");
}
$("#patient").onchange = showReports;
$("#ingest").onclick = async () => {
  const b = $("#ingest"); b.disabled = true; $("#ingestOut").textContent = "SelfGraph is extracting into HydraDB…";
  const t = performance.now();
  try {
    const r = await api(`/api/patients/${state.pid}/ingest`, { method: "POST" });
    $("#ingestOut").textContent = `${r.reports} reports → ${r.entities} entities, ${r.relations} relations in ${r.namespace} (${((performance.now() - t) / 1000).toFixed(1)} s)`;
  } catch (e) { $("#ingestOut").textContent = "Failed: " + e.message; }
  b.disabled = false;
};
$("#ocrBtn").onclick = async () => {
  const f = $("#rImg").files[0];
  if (!f) return alert("Choose a photo first");
  if (!$("#ocrOk").checked) return alert("Tick the consent box first: the photo is sent to the OpenAI API.");
  const fd = new FormData(); fd.append("file", f);
  $("#ocrBtn").disabled = true;
  const r = await fetch("/api/ocr", { method: "POST", body: fd }).then((x) => x.json());
  $("#rText").value = r.draft || ""; $("#ocrBtn").disabled = false;
};
$("#saveReport").onclick = async () => {
  const pid = ($("#newPid").value || state.pid).trim().toLowerCase();
  const body = { name: $("#rName").value || "Report", day: +$("#rDay").value || 0, text: $("#rText").value };
  if (!body.text.trim()) return alert("Report text is empty");
  await api(`/api/patients/${pid}/reports`, { method: "POST", body: JSON.stringify(body) });
  state.pid = pid; await loadPatients();
};

// ---------- 2 safety ----------
$("#safetyNext").onclick = () => {
  const any = [...document.querySelectorAll("#befast input")].some((i) => i.checked);
  state.answers = { shoulder_pain: $("#qShoulder").checked, dizzy: $("#qDizzy").checked };
  if (any) { $("#emergency").hidden = false; say("Stop. This may be a new stroke. Call 108 now."); return; }
  $("#emergency").hidden = true; go(3);
};

// ---------- 3 camera ----------
const WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm";
async function models() {
  if (state.face) return;
  $("#camStatus").textContent = "Loading models…";
  const fs = await FilesetResolver.forVisionTasks(WASM);
  state.face = await FaceLandmarker.createFromOptions(fs, { runningMode: "VIDEO", numFaces: 1, baseOptions: {
    modelAssetPath: "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task", delegate: "GPU" } });
  state.hand = await HandLandmarker.createFromOptions(fs, { runningMode: "VIDEO", numHands: 1, baseOptions: {
    modelAssetPath: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task", delegate: "GPU" } });
  $("#camStatus").textContent = "";
}
async function camera(video) {
  if (!state.stream) state.stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
  video.srcObject = state.stream; await video.play();
}
const P = (lm, i, w, h) => ({ x: lm[i].x * w, y: lm[i].y * h });
const D = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const pct = (arr, q) => { const s = [...arr].sort((a, b) => a - b); return s.length ? s[Math.min(s.length - 1, Math.floor(q * s.length))] : NaN; };
const med = (arr) => pct(arr, 0.5);

// Face Mesh indices, subject's right / left (unmirrored image: subject's right is image left)
const F = { eyeR: 33, eyeL: 263, mouthR: 61, mouthL: 291, browR: 105, browL: 334, lidUpR: 159, lidLoR: 145, lidUpL: 386, lidLoL: 374, nose: 1 };
function faceFeatures(lm, w, h) {
  const p = (i) => P(lm, i, w, h);
  const io = D(p(F.eyeR), p(F.eyeL));
  const mid = { x: (p(F.eyeR).x + p(F.eyeL).x) / 2 };
  const ang = (a, b) => (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
  return {
    io, yaw: Math.abs(p(F.nose).x - mid.x) / io,
    cornerR: D(p(F.mouthR), p(F.eyeR)) / io, cornerL: D(p(F.mouthL), p(F.eyeL)) / io,
    browR: D(p(F.browR), p(F.lidUpR)) / io, browL: D(p(F.browL), p(F.lidUpL)) / io,
    lidR: D(p(F.lidUpR), p(F.lidLoR)) / io, lidL: D(p(F.lidUpL), p(F.lidLoL)) / io,
    tilt: ang(p(F.mouthR), p(F.mouthL)) - ang(p(F.eyeR), p(F.eyeL)),
  };
}
function drawPts(ctx, lm, idx, w, h, color = "#4fc3f7") {
  ctx.clearRect(0, 0, w, h); ctx.fillStyle = color;
  for (const i of idx) { const q = P(lm, i, w, h); ctx.beginPath(); ctx.arc(q.x, q.y, 4, 0, 7); ctx.fill(); }
}
async function record(video, canvas, detector, kind, seconds, onFrame) {
  const ctx = canvas.getContext("2d"); canvas.width = video.videoWidth; canvas.height = video.videoHeight;
  const t0 = performance.now(); let frames = 0, hits = 0;
  while (performance.now() - t0 < seconds * 1000) {
    const now = performance.now();
    const res = kind === "face" ? detector.detectForVideo(video, now) : detector.detectForVideo(video, now);
    frames++;
    const lm = kind === "face" ? res.faceLandmarks?.[0] : res.landmarks?.[0];
    if (lm) { hits++; onFrame(lm, canvas.width, canvas.height, ctx); } else ctx.clearRect(0, 0, canvas.width, canvas.height);
    await new Promise((r) => requestAnimationFrame(r));
  }
  return hits / Math.max(frames, 1);
}
function ratioOf(r, l, higherIsBetter = true) {
  const weakR = higherIsBetter ? r < l : r > l;
  const lo = Math.min(r, l), hi = Math.max(r, l);
  return { ratio: hi > 0 ? +(lo / hi).toFixed(2) : null, side: weakR ? "right" : "left", right: +r.toFixed(3), left: +l.toFixed(3) };
}
function show(m) {
  const names = { "m:smile_excursion": "Smile lift", "m:mouth_rest_droop": "Mouth level at rest", "m:brow_raise": "Eyebrow lift",
    "m:eye_closure": "Eye closure", "m:finger_ext": "Hand opening", "m:open_close": "Open-close speed" };
  $("#baselineOut").innerHTML = Object.entries(state.baseline).map(([k, v]) => `<div class="meas ${v.ratio < 0.8 ? "low" : ""}">
    ${names[k] || k}<br><b>${v.ratio ?? "–"}</b> <span class="muted">weaker: ${v.side}, tracking ${Math.round(100 * (v.quality ?? 0))}%</span></div>`).join("");
}

$("#faceTest").onclick = async () => {
  const video = $("#video"), canvas = $("#overlay");
  await models(); await camera(video);
  const phases = [["rest", "Look at the camera. Relax your face.", 3], ["smile", "Smile gently. Show your teeth.", 3],
    ["brow", "Raise your eyebrows.", 3], ["eyes", "Close your eyes gently.", 3]];
  const data = {}; let quality = [];
  for (const [key, text, s] of phases) {
    say(text); await sleep(900);
    data[key] = [];
    const q = await record(video, canvas, state.face, "face", s, (lm, w, h, ctx) => {
      const f = faceFeatures(lm, w, h); if (f.yaw < 0.2) data[key].push(f);
      drawPts(ctx, lm, Object.values(F), w, h);
    });
    quality.push(q);
  }
  say("Done. Thank you.");
  const m = (k, f) => med(data[k].map((x) => x[f]));
  const lo = (k, f) => pct(data[k].map((x) => x[f]), 0.1), hi = (k, f) => pct(data[k].map((x) => x[f]), 0.9);
  const qual = +Math.min(...quality).toFixed(2);
  const smile = ratioOf(m("rest", "cornerR") - lo("smile", "cornerR"), m("rest", "cornerL") - lo("smile", "cornerL"));
  const brow = ratioOf(hi("brow", "browR") - m("rest", "browR"), hi("brow", "browL") - m("rest", "browL"));
  const eye = ratioOf(1 - lo("eyes", "lidR") / m("rest", "lidR"), 1 - lo("eyes", "lidL") / m("rest", "lidL"));
  const tilt = m("rest", "tilt");
  state.baseline["m:smile_excursion"] = { ...smile, quality: qual };
  state.baseline["m:brow_raise"] = { ...brow, quality: qual };
  state.baseline["m:eye_closure"] = { ...eye, quality: qual };
  state.baseline["m:mouth_rest_droop"] = { ratio: +(1 - Math.min(Math.abs(tilt) / 10, 1)).toFixed(2), side: tilt > 0 ? "left" : "right", tilt_deg: +tilt.toFixed(1), quality: qual };
  if (qual < 0.6) $("#camStatus").textContent = "Tracking was poor (light, angle or distance): results not used.";
  if (qual < 0.6) for (const k of ["m:smile_excursion", "m:brow_raise", "m:eye_closure", "m:mouth_rest_droop"]) state.baseline[k].ratio = null;
  show();
};

function openness(lm, w, h) {
  const p = (i) => P(lm, i, w, h), palm = D(p(0), p(9));
  return [8, 12, 16, 20].reduce((s, i) => s + D(p(i), p(0)), 0) / 4 / palm;
}
function cycles(series) {
  const a = pct(series, 0.05), b = pct(series, 0.95), lo = a + 0.3 * (b - a), hi = a + 0.7 * (b - a);
  let n = 0, low = true;
  for (const v of series) { if (low && v > hi) { n++; low = false; } else if (!low && v < lo) low = true; }
  return n;
}
$("#handTest").onclick = async () => {
  const video = $("#video"), canvas = $("#overlay");
  await models(); await camera(video);
  const out = {};
  for (const side of ["right", "left"]) {
    say(`Use only your ${side.toUpperCase()} hand. Open and close it, fast, for 10 seconds.`); await sleep(2500);
    const series = [];
    out[side] = { q: await record(video, canvas, state.hand, "hand", 10, (lm, w, h, ctx) => {
      series.push(openness(lm, w, h)); drawPts(ctx, lm, [0, 4, 8, 12, 16, 20], w, h, "#ffb74d"); }) };
    out[side].open = pct(series, 0.95); out[side].cycles = cycles(series);
  }
  say("Done. Thank you.");
  const qual = +Math.min(out.right.q, out.left.q).toFixed(2);
  state.baseline["m:finger_ext"] = { ...ratioOf(out.right.open, out.left.open), quality: qual };
  state.baseline["m:open_close"] = { ...ratioOf(out.right.cycles, out.left.cycles), quality: qual };
  if (qual < 0.6) { $("#camStatus").textContent = "Hand tracking was poor: results not used.";
    state.baseline["m:finger_ext"].ratio = null; state.baseline["m:open_close"].ratio = null; }
  show();
};
$("#skipCam").onclick = () => { state.baseline = {}; show(); makePlan(); };
$("#toPlan").onclick = () => makePlan();

// ---------- 4 plan ----------
const arrow = '<span class="arrow" aria-hidden="true">→</span>';
function srcCard(s) {
  if (s.kind === "camera") return `<div class="card"><span class="k">Measured by camera</span>${esc(s.name)}: <b>${s.ratio}</b> (weaker ${esc(s.side)}), tracking ${Math.round(100 * (s.quality || 0))}%</div>`;
  return `<div class="card"><span class="k">Report${s.day != null ? ", day " + s.day : ""}</span>${esc(s.report)}: “${esc(s.quote)}”</div>`;
}
function studyCard(s) {
  return `<div class="card study"><span class="k">Evidence</span><span class="badge ${esc(s.strength)}">${esc(s.strength)}</span><span class="badge">${esc(s.design)}${s.n ? ", n=" + s.n : ""}</span>${s.year}<br>
    <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a><br><i>${esc(s.quote)}</i></div>`;
}
function graphSvg(ex) {
  const p = ex.paths[0], nodes = [[p.source[0]?.kind === "camera" ? "Camera" : "Report", "#e3f4ea"], [p.impairment, "#fff4e0"], [ex.name, "#e6efff"],
    ...p.studies.slice(0, 3).map((s) => [s.title.slice(0, 34) + (s.title.length > 34 ? "…" : ""), "#f3e8ff"])];
  const W = 190, H = 46; let svg = `<svg class="g" width="${W * 4 + 40}" height="${Math.max(3, nodes.length - 3) * 56 + 10}" role="img" aria-label="evidence path graph">`;
  const pos = nodes.map((n, i) => (i < 3 ? [i * (W + 10), 5] : [3 * (W + 10), 5 + (i - 3) * 56]));
  const line = (a, b, t) => `<line x1="${pos[a][0] + W - 20}" y1="${pos[a][1] + H / 2}" x2="${pos[b][0]}" y2="${pos[b][1] + H / 2}" stroke="#8a9aa8"/><text x="${(pos[a][0] + W - 20 + pos[b][0]) / 2 - 20}" y="${(pos[a][1] + pos[b][1]) / 2 + H / 2 - 4}" fill="#5b6b78">${t}</text>`;
  svg += line(0, 1, "indicates") + line(2, 1, "targets");
  for (let i = 3; i < nodes.length; i++) svg += line(2, i, "supported by");
  nodes.forEach(([t, c], i) => (svg += `<rect x="${pos[i][0]}" y="${pos[i][1]}" width="${W - 20}" height="${H}" rx="9" fill="${c}" stroke="#c9d3dc"/><text x="${pos[i][0] + 8}" y="${pos[i][1] + 27}">${esc(t.slice(0, 30))}</text>`));
  return svg + "</svg>";
}
async function makePlan() {
  go(4); $("#plan").innerHTML = '<p class="big">Reading the patient graph and the rehab graph from HydraDB…</p>';
  const p = await api(`/api/patients/${state.pid}/plan`, { method: "POST", body: JSON.stringify({ baseline: state.baseline, answers: state.answers }) });
  state.lastPlan = p;
  const prec = p.precautions.map((x) => `<div class="prec"><b>${esc(x.name)}</b><span>${esc(x.rule)}<br><q>${esc(x.sources[0]?.report)}${x.sources[0]?.day != null ? ", day " + x.sources[0].day : ""}: ${esc(x.sources[0]?.quote)}</q></span></div>`).join("");
  const imps = p.impairments.map((i) => `<span class="chip ${i.status}" title="${i.status}">${esc(i.name)} · ${i.status.replace("_", " ")}</span>`).join("");
  const exs = p.plan.map((x, n) => `<div class="ex"><h3>${n + 1}. ${esc(x.name)} ${x.status !== "existing" ? `<span class="badge">${x.status === "replace" ? "replaces old" : "new"}</span>` : ""}</h3>
    <div class="plain">${esc(x.plain)}</div><div class="meta">Dose: ${esc(x.dose)} · camera confidence: ${esc(x.camera)}${x.note ? " · " + esc(x.note) : ""}</div>
    ${x.paths.map((pa) => `<div class="path">${pa.source.map(srcCard).join("")}${arrow}<div class="card"><span class="k">Impairment (${pa.impairment_status.replace("_", " ")})</span>${esc(pa.impairment)}</div>${arrow}<div class="card"><span class="k">Exercise</span>${esc(x.name)}</div>${arrow}${pa.studies.map(studyCard).join("")}</div>`).join("")}
    <details><summary>Show graph</summary>${graphSvg(x)}</details>
    ${x.region === "face" ? `<button class="practiceBtn" data-name="${esc(x.name)}" data-plain="${esc(x.plain)}">Practise with camera</button>` : ""}</div>`).join("");
  const blocked = p.blocked.length ? `<div class="blocked"><b>Not recommended now</b>${p.blocked.map((b) => `<div>${esc(b.name)}: ${esc(b.because_names.join(", "))}</div>`).join("")}</div>` : "";
  const flags = p.data_flags.length ? `<div class="flags"><b>Check these records</b>${p.data_flags.map((f) => `<div>• ${esc(f)}</div>`).join("")}</div>` : "";
  $("#plan").innerHTML = `
    <div class="stats">Stage: <b>${p.stage ?? "unknown"}</b>${p.days_since_last_stroke_report != null ? ` (${p.days_since_last_stroke_report} days after the last stroke report)` : ""} ·
      likely affected side: <b>${p.affected_side_hypothesis.join(", ") || "unknown"}</b> · patient graph: ${p.graph.patient_entities} entities / ${p.graph.patient_relations} relations ·
      rehab graph read ${p.graph.kb_read_ms} ms · plan ${p.latency_ms} ms</div>
    <div class="banner"><h3>Safety rules for this patient (fixed code, not AI)</h3>${prec || "None found"}</div>
    <h3>What we think is affected</h3><div class="chips">${imps}</div>
    <h3>Suggested exercises (draft for the therapist)</h3>${exs || "<p>No exercise could be suggested safely. Ask the therapist.</p>"}
    ${blocked}${flags}
    <div class="ask"><h3>Ask why</h3><div class="row"><input id="q" size="60" placeholder="e.g. Why is the arm exercise only up to shoulder height?" aria-label="question">
      <button id="askBtn" class="primary">Ask</button></div><div id="askOut"></div></div>
    <p class="muted">${esc(p.disclaimer)}</p>`;
  $("#askBtn").onclick = askWhy;
  document.querySelectorAll(".practiceBtn").forEach((b) => (b.onclick = () => practise(b.dataset.name, b.dataset.plain)));
}

async function askWhy() {
  const q = $("#q").value.trim(); if (!q) return;
  $("#askOut").innerHTML = '<p class="muted">Retrieving from the patient graph and the rehab graph in HydraDB…</p>';
  const r = await api(`/api/patients/${state.pid}/ask`, { method: "POST", body: JSON.stringify({ question: q }) });
  if (r.refused) { $("#askOut").innerHTML = `<div class="banner"><b>${esc(r.answer)}</b><div class="muted">Fixed rule, no AI.</div></div>`; return; }
  const link = (t) => esc(t).replace(/\[(\d+)\]/g, '<a href="#ctx$1">[$1]</a>');
  $("#askOut").innerHTML = `<div class="ex"><div class="plain">${link(r.answer)}</div>
    <div class="meta">${r.citations.ok ? "All citations point to real context items" : "Unknown citation numbers: " + r.citations.unknown.join(", ")} ·
    ${r.citations.uncited_sentences} sentences without a citation · retrieval ${r.retrieval_ms} ms · total ${r.latency_ms} ms · $${r.usd}</div>
    <details><summary>Context (${r.context.length} items)</summary>${r.context.map((c) => `<div id="ctx${c.n}" class="card" style="max-width:none;margin:4px 0"><span class="k">[${c.n}] ${esc(c.from)} · ${esc(c.kind || "")}</span>${esc(c.text)}</div>`).join("")}</details></div>`;
}

// ---------- face practice: live left/right feedback ----------
let practising = false;
async function practise(name, plain) {
  await models();
  const video = $("#pvideo"), canvas = $("#poverlay");
  $("#practice").hidden = false; $("#ptext").textContent = plain; say(plain);
  await camera(video); practising = true;
  const ctx = canvas.getContext("2d"); canvas.width = video.videoWidth; canvas.height = video.videoHeight;
  let rest = null;
  while (practising) {
    const res = state.face.detectForVideo(video, performance.now()); const lm = res.faceLandmarks?.[0];
    if (lm) {
      const f = faceFeatures(lm, canvas.width, canvas.height);
      rest = rest || f;
      const r = Math.max(0, rest.cornerR - f.cornerR), l = Math.max(0, rest.cornerL - f.cornerL);
      $("#barR").style.width = Math.min(100, r * 900) + "%"; $("#barL").style.width = Math.min(100, l * 900) + "%";
      drawPts(ctx, lm, [F.mouthR, F.mouthL, F.eyeR, F.eyeL], canvas.width, canvas.height);
    }
    await new Promise((r) => requestAnimationFrame(r));
  }
}
$("#pclose").onclick = () => { practising = false; $("#practice").hidden = true; };

loadPatients();
