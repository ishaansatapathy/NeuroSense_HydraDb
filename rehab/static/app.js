// NeuroSense Graph front end: reports -> safety check -> webcam baseline -> plan with evidence paths.
// Camera work runs in the browser (MediaPipe Tasks); only the numbers are sent to the server, never video.
import { FilesetResolver, FaceLandmarker, HandLandmarker } from "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";

const $ = (s) => document.querySelector(s);
const state = { pid: "demo", baseline: {}, answers: {}, face: null, hand: null, stream: null };
// relative to the page, so the app works at / on its own and at /evidence/ inside the NeuroSense app
const api = async (path, opts = {}) => {
  const r = await fetch(path.slice(1), { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const say = (t) => { $("#prompt").textContent = t; try { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(t)); } catch {} };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------- scrolling: Lenis smooth scroll, a light drift on the hero frames, reveals as sections arrive ----------
document.documentElement.classList.add("js");
const inApp = document.documentElement.classList.contains("in-app");
if (inApp) $(".brand").setAttribute("href", "/");
const calmMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
const lenis = !calmMotion && globalThis.Lenis ? new globalThis.Lenis({ lerp: 0.11, wheelMultiplier: 0.9 }) : null;
if (lenis) {
  const raf = (t) => { lenis.raf(t); requestAnimationFrame(raf); };
  requestAnimationFrame(raf);
  const frames = [...document.querySelectorAll(".frame[data-speed]")];
  const wide = matchMedia("(min-width: 861px)");
  lenis.on("scroll", ({ scroll }) => {
    if (!wide.matches || scroll > innerHeight * 1.2) return;
    for (const f of frames) f.style.transform = `translate3d(0, ${(-scroll * f.dataset.speed).toFixed(1)}px, 0)`;
  });
}
const BAR = 56;
function scrollToEl(el) {
  if (!el) return;
  if (lenis) lenis.scrollTo(el, { offset: -BAR, duration: 1.1 });
  else window.scrollTo({ top: el.getBoundingClientRect().top + scrollY - BAR });
}
document.querySelectorAll('a[href^="#"]').forEach((a) => a.addEventListener("click", (e) => {
  const el = document.querySelector(a.getAttribute("href")); if (!el) return;
  e.preventDefault(); scrollToEl(el);
}));
const seen = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); seen.unobserve(e.target); } }),
  { rootMargin: "0px 0px -12% 0px" });
document.querySelectorAll("[data-reveal]").forEach((el) => seen.observe(el));

// ---------- steps ----------
function go(n) {
  document.querySelectorAll(".step").forEach((s) => s.classList.toggle("on", s.id === `step${n}`));
  document.querySelectorAll(".steps button").forEach((b) => {
    b.classList.toggle("on", b.dataset.step == n);
    if (b.dataset.step == n) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
  });
  lenis?.resize();
  scrollToEl($("#app"));
}
document.querySelectorAll(".steps button").forEach((b) => (b.onclick = () => go(b.dataset.step)));
document.querySelectorAll("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go)));

// ---------- 1 reports ----------
async function loadPatients() {
  const ps = await api("/api/patients");
  $("#patient").innerHTML = ps.map((p) => `<option value="${p.id}">${esc(p.label)}, ${p.reports} reports</option>`).join("");
  $("#patient").value = state.pid;
  await showReports();
}
async function showReports() {
  state.pid = $("#patient").value;
  const d = await api(`/api/patients/${state.pid}`);
  // one column per day, in order, like a diary
  const days = new Map();
  for (const r of [...d.reports].sort((a, b) => (a.day ?? 0) - (b.day ?? 0))) {
    const k = r.day ?? 0; if (!days.has(k)) days.set(k, []); days.get(k).push(r);
  }
  const KIND = { imaging: "imaging", discharge: "discharge", clinic: "clinic" };
  $("#reports").innerHTML = [...days].map(([day, rs]) => `<div class="day-col"><h4>Day ${day}<small>${day === 0 ? "first report" : "after the first"}</small></h4>
    ${rs.map((r) => `<article class="report ${KIND[r.kind] || "other"}"><b>${esc(r.name)}</b>${esc(r.text)}</article>`).join("")}</div>`).join("")
    || '<p class="note">No reports yet. Add one below, typed or from a photo.</p>';
  lenis?.resize();
}
$("#patient").onchange = showReports;
$("#ingest").onclick = async () => {
  const b = $("#ingest"); b.disabled = true; $("#ingestOut").textContent = "Reading the reports with SelfGraph into HydraDB…";
  const t = performance.now();
  try {
    const r = await api(`/api/patients/${state.pid}/ingest`, { method: "POST" });
    $("#ingestOut").textContent = `Read ${r.reports} reports: ${r.entities} findings and ${r.relations} links between them, in ${((performance.now() - t) / 1000).toFixed(1)} s.`;
  } catch (e) { $("#ingestOut").textContent = "The reports were not read: " + e.message + ". Check that HydraDB is running (make hydradb-up) and try again."; }
  b.disabled = false;
};
$("#ocrBtn").onclick = async () => {
  const f = $("#rImg").files[0];
  if (!f) return alert("Choose a photo first");
  if (!$("#ocrOk").checked) return alert("Tick the consent box first: the photo is sent to the OpenAI API.");
  const fd = new FormData(); fd.append("file", f);
  $("#ocrBtn").disabled = true;
  const r = await fetch("api/ocr", { method: "POST", body: fd }).then((x) => x.json());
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
  $("#baselineOut").innerHTML = Object.entries(state.baseline).map(([k, v]) => `<div class="meas ${v.ratio != null && v.ratio < 0.8 ? "low" : ""}">
    ${names[k] || k}<b>${v.ratio ?? "–"}</b><span>Weaker side: ${v.side}. Tracked in ${Math.round(100 * (v.quality ?? 0))}% of frames.</span></div>`).join("");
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
const STATUS = { confirmed: "measured", borderline: "borderline", unmeasured: "not measured yet", not_confirmed: "not seen",
  no_movement: "no movement yet" };
function srcCard(s) {
  if (s.kind === "camera") return `<div class="card"><span class="k">Measured by the camera</span>${esc(s.name)}: <b>${s.ratio}</b>, weaker ${esc(s.side)}</div>`;
  return `<div class="card"><span class="k">${esc(s.report)}${s.day != null ? ", day " + s.day : ""}</span>“${esc(s.quote)}”</div>`;
}
function studyCard(s) {
  return `<div class="card study"><span class="k">${esc(s.design)}${s.n ? ", " + s.n + " people" : ""}, ${s.year}. Evidence: ${esc(s.strength)}</span>
    <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a><br><i>${esc(s.quote)}</i></div>`;
}
function graphSvg(ex) {
  // dark page: report lilac, weakness off-white, exercise sand, studies dark with light text
  const p = ex.paths[0], nodes = [[p.source[0]?.kind === "camera" ? "Camera" : "Report", "#b9a8ff"], [p.impairment, "#f1efe9"], [ex.name, "#e6d8b8"],
    ...p.studies.slice(0, 3).map((s) => [s.title.slice(0, 34) + (s.title.length > 34 ? "…" : ""), "#151515"])];
  const W = 190, H = 46; let svg = `<svg class="g" width="${W * 4 + 40}" height="${Math.max(3, nodes.length - 3) * 56 + 10}" role="img" aria-label="evidence path graph">`;
  const pos = nodes.map((n, i) => (i < 3 ? [i * (W + 10), 5] : [3 * (W + 10), 5 + (i - 3) * 56]));
  const line = (a, b, t) => `<line x1="${pos[a][0] + W - 20}" y1="${pos[a][1] + H / 2}" x2="${pos[b][0]}" y2="${pos[b][1] + H / 2}" stroke="#8f8f8f"/><text x="${(pos[a][0] + W - 20 + pos[b][0]) / 2 - 20}" y="${(pos[a][1] + pos[b][1]) / 2 + H / 2 - 4}" fill="#8f8f8f">${t}</text>`;
  svg += line(0, 1, "indicates") + line(2, 1, "targets");
  for (let i = 3; i < nodes.length; i++) svg += line(2, i, "supported by");
  nodes.forEach(([t, c], i) => (svg += `<rect x="${pos[i][0]}" y="${pos[i][1]}" width="${W - 20}" height="${H}" fill="${c}" stroke="#3a3a3a"/><text x="${pos[i][0] + 8}" y="${pos[i][1] + 27}" fill="${c === "#151515" ? "#f1efe9" : "#000"}">${esc(t.slice(0, 30))}</text>`));
  return svg + "</svg>";
}
// the first exercise's reason as a row of frames: source -> weakness -> exercise -> each study
function why(x) {
  const pa = x.paths[0], s = pa.source[0];
  const nodes = [
    s?.kind === "camera" ? ["The camera measured", `${s.name}: ${s.ratio}`, `Weaker side: ${s.side}. 1.0 would be equal.`, "Camera"]
      : ["Your report says", s ? `“${s.quote}”` : "Your reports", s ? `${s.report}${s.day != null ? ", day " + s.day : ""}` : "", "Report"],
    ["Which points to", pa.impairment, `Status: ${STATUS[pa.impairment_status] || pa.impairment_status}`, "Weakness"],
    ["So the plan has", x.name, `${x.plain} Dose: ${x.dose}.`, "Exercise"],
    ...pa.studies.map((st) => ["Because of", st.title, `${esc(st.quote)} <a href="${esc(st.url)}" target="_blank" rel="noopener">Read the source</a>`,
      `${st.design}, ${st.year}`, true]),
  ];
  return `<section class="why" aria-label="Why the first exercise is in the plan">
    <h3>Why “${esc(x.name)}” comes first</h3>
    <div class="path-row">${nodes.map(([k, t, p, tag, raw], i) => `<div class="node n${Math.min(i, 3)}" data-reveal style="--d:${i}"><small>${esc(k)}</small>
      <strong>${esc(t)}</strong>${p ? `<p>${raw ? p : esc(p)}</p>` : ""}<span class="tag">${esc(tag)}</span></div>`).join("")}</div></section>`;
}

async function makePlan() {
  go(4); $("#plan").innerHTML = '<p class="big">Reading this patient\'s graph and the rehab graph from HydraDB…</p>';
  let p;
  try { p = await api(`/api/patients/${state.pid}/plan`, { method: "POST", body: JSON.stringify({ baseline: state.baseline, answers: state.answers }) }); }
  catch (e) { $("#plan").innerHTML = `<p class="empty">The plan could not be made: ${esc(e.message)}. Check that the server and HydraDB are running, then press Make the plan again.</p>`; return; }
  state.lastPlan = p;
  const rules = p.precautions.map((x) => `<p class="rule"><strong class="mark">${esc(x.name)}.</strong> ${esc(x.rule)}
    <q>${esc(x.sources[0]?.report)}${x.sources[0]?.day != null ? ", day " + x.sources[0].day : ""}: ${esc(x.sources[0]?.quote)}</q></p>`).join("");
  const imps = p.impairments.map((i) => `<span class="chip ${i.status}">${esc(i.name)}: ${STATUS[i.status] || i.status}</span>`).join("");
  const exs = p.plan.map((x, n) => `<article class="ex"><h3><span class="n">${n + 1}</span>${esc(x.name)} ${x.status !== "existing" ? `<span class="chip-new">${x.status === "replace" ? "replaces an old exercise" : "new"}</span>` : ""}</h3>
    <div class="plain">${esc(x.plain)}</div><div class="meta">Dose: ${esc(x.dose)}. Camera tracking: ${esc(x.camera)}.${x.note ? " " + esc(x.note) : ""}</div>
    ${x.paths.map((pa) => `<div class="path">${pa.source.map(srcCard).join("")}<div class="card"><span class="k">Weakness, ${STATUS[pa.impairment_status] || pa.impairment_status}</span>${esc(pa.impairment)}</div>${pa.studies.map(studyCard).join("")}</div>`).join("")}
    <details><summary>Show as a graph</summary>${graphSvg(x)}</details>
    ${x.region === "face" ? `<button class="btn practiceBtn" data-name="${esc(x.name)}" data-plain="${esc(x.plain)}">Practise with the camera</button>` : ""}</article>`).join("");
  const blocked = p.blocked.length ? `<div class="blocked"><h3>Not in the plan for now</h3>${p.blocked.map((b) => `<div><b>${esc(b.name)}</b>: ${esc(b.because_names.join("; "))}</div>`).join("")}</div>` : "";
  const flags = p.data_flags.length ? `<div class="flags blocked"><h3>Check these records</h3>${p.data_flags.map((f) => `<div>${esc(f)}</div>`).join("")}</div>` : "";
  $("#plan").innerHTML = `
    <div class="plan-head"><h2>Draft plan</h2></div>
    <p class="facts"><span>Stage: <b>${p.stage ?? "unknown"}</b>${p.days_since_last_stroke_report != null ? `, ${p.days_since_last_stroke_report} days after the last stroke report` : ""}</span>
      <span>Likely weaker side: <b>${p.affected_side_hypothesis.join(", ") || "unknown"}</b></span>
      <span>From ${p.graph.patient_entities} findings in the reports, made in ${Math.round(p.latency_ms)} ms</span></p>
    ${p.plan.length ? why(p.plan[0]) : ""}
    <div class="plan-grid">
      <aside class="sheet" aria-label="Safety rules and findings">
        <h3>Safety rules for this patient</h3>${rules || '<p class="rule">None found in the reports.</p>'}
        <p class="note">These come from fixed rules on the reports, not from AI.</p>
        <h3>What may be affected</h3><div class="chips">${imps || '<span class="note">Nothing yet: add reports or do the camera test.</span>'}</div>
        ${blocked}${flags}
      </aside>
      <div>
        ${exs || '<p class="empty">No exercise can be suggested safely from what we know. The therapist decides how to start.</p>'}
        <section class="ask" aria-label="Ask why"><h3>Ask why</h3>
          <p class="note" style="color:var(--mute)">Ask in English, Hindi or Hinglish. Every sentence of the answer is checked against the source it cites.</p>
          <div class="row"><input id="q" placeholder="e.g. Why does the arm exercise stop at shoulder height?" aria-label="Your question">
          <button id="askBtn" class="btn primary">Ask</button></div><div id="askOut" aria-live="polite"></div></section>
      </div>
    </div>
    ${inApp && p.plan.length ? '<a class="btn solid big" href="/session">Start the exercises <span aria-hidden="true">+</span></a>' : ""}
    <p class="note">${esc(p.disclaimer)}</p>`;
  $("#askBtn").onclick = askWhy;
  $("#q").onkeydown = (e) => { if (e.key === "Enter") askWhy(); };
  document.querySelectorAll(".practiceBtn").forEach((b) => (b.onclick = () => practise(b.dataset.name, b.dataset.plain)));
  document.querySelectorAll("#plan [data-reveal]").forEach((el) => seen.observe(el));
  lenis?.resize();
}

async function askWhy() {
  const q = $("#q").value.trim(); if (!q) return;
  $("#askBtn").disabled = true;
  $("#askOut").innerHTML = '<p class="answer" style="color:var(--mute)">Finding the reports and studies that answer this…</p>';
  let r;
  try { r = await api(`/api/patients/${state.pid}/ask`, { method: "POST", body: JSON.stringify({ question: q }) }); }
  catch (e) { $("#askOut").innerHTML = `<p class="refused">No answer: ${esc(e.message)}. Try again in a moment.</p>`; $("#askBtn").disabled = false; return; }
  $("#askBtn").disabled = false;
  if (r.refused) { $("#askOut").innerHTML = `<p class="refused">${esc(r.answer)}</p><p class="legend">A fixed rule answered this, not AI.</p>`; return; }
  const link = (t) => esc(t).replace(/\[(\d+)\]/g, '<a href="#ctx$1">[$1]</a>');
  const rows = r.citations.sentences || [];
  const body = rows.length ? rows.map((s) => `<span class="${s.status === "supported" ? "s-ok" : s.status === "unsupported" || s.status === "uncited" ? "s-bad" : ""}"
      ${s.missing ? `title="The cited source does not mention ${esc(s.missing.join(", "))}"` : ""}>${link(s.sentence)}</span>`).join(" ") : link(r.answer);
  const bad = r.citations.unsupported || 0;
  $("#askOut").innerHTML = `<p class="answer">${body}</p>
    <p class="legend"><span><span class="s-ok">Backed by the cited source</span></span>
      <span>${bad ? `${bad} sentence${bad > 1 ? "s" : ""} not backed: treat ${bad > 1 ? "them" : "it"} with care` : "Every checked sentence is backed"}${r.citations.repaired ? ", after one automatic correction" : ""}</span>
      <span>Found in ${r.retrieval_ms} ms, answered in ${(r.latency_ms / 1000).toFixed(1)} s</span></p>
    <details><summary>The ${r.context.length} sources it read</summary>${r.context.map((c) => `<div id="ctx${c.n}" class="ctx"><b>[${c.n}] ${esc(c.from)}</b><br>${esc(c.text)}</div>`).join("")}</details>`;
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

// #plan opens straight on the plan (reports only): a link a therapist can share, and the demo's quickest path
loadPatients().then(() => { if (location.hash === "#plan") makePlan(); });
