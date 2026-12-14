"""
See the graph a question walks: python -m ng.viz --id Medical-baed6d13   (or --q "your question")
Writes runs/graph_view.html (one self-contained file, no CDN) and prints its path.

What it draws, for one question:
  orange   seed entities: named in the question, or ends of the relations that best match it
  blue     other entities the walk reached (size = personalised PageRank mass)
  green    the sentences the graph chose for the answer (S1 = best), linked to the entities they mention
  lines    SelfGraph relations between the shown entities (labelled), and entity -> sentence mentions
If the question is in the dev split and has been answered, the panel shows both answers and their scores.
"""
from __future__ import annotations

import argparse
import html
import json
from collections import defaultdict

from . import config, data
from .factgraph import _WORD, _ngrams, graph

MAX_ENTITIES = 32
MAX_SENTENCES = 10


def build(question: str) -> dict:
    g = graph()
    order, facts = g.rank(question)
    x = g.last_x
    sents = [int(u) for u in order[:MAX_SENTENCES]]
    unit_ents: dict[int, set[int]] = defaultdict(set)
    for e, us in g.mentions.items():
        for u in us:
            if u in sents:
                unit_ents[u].add(e)
    seeds = set()
    for t in g.last_top_t:
        a, b, _ = g.triples[t]
        seeds |= {a, b}
    for gram in set(_ngrams(_WORD.findall(question.lower()))):
        seeds |= set(g.lex.get(gram, ()))
    cand = set(seeds) | {e for u in sents for e in unit_ents[u]}
    ents, names = [], set()
    for e in sorted(cand, key=lambda e: (e not in seeds, -x[e])):   # one node per name: SelfGraph can keep
        key = g.ent_names[e].lower()                                 # same-name entities of different types apart
        if key not in names and len(ents) < MAX_ENTITIES:
            names.add(key)
            ents.append(e)
    keep = set(ents)
    top = max(float(x[e]) for e in ents) if ents else 1.0
    nodes = [{"id": f"e{e}", "label": g.ent_names[e], "kind": "seed" if e in seeds else "entity",
              "type": g.ent_types[e], "w": float(x[e]) / top} for e in ents]
    for r, u in enumerate(sents, 1):
        nodes.append({"id": f"s{u}", "label": f"S{r}", "kind": "sentence", "text": g.units[u].text,
                      "chunk": g.units[u].chunk, "w": 0.6})
    links = []
    for a, b, t in g.triples:
        if a in keep and b in keep:
            links.append({"s": f"e{a}", "t": f"e{b}", "label": t.lower().replace("_", " "), "kind": "rel"})
    for u in sents:
        for e in unit_ents[u] & keep:
            links.append({"s": f"e{e}", "t": f"s{u}", "label": "", "kind": "mention"})
    return {"question": question, "facts": facts, "nodes": nodes, "links": links,
            "stats": {"entities": g.n_e, "relations": len(g.triples), "sentences": len(g.units),
                      "mentions": sum(len(v) for v in g.mentions.values())}}


def answers_for(qid: str) -> list[dict]:
    out = []
    for arm in ("factgraph", "vector"):
        try:
            a = {r["id"]: r for r in json.loads((config.RUNS / f"answers_{arm}_dev.json").read_text(encoding="utf-8"))}
            s = {r["id"]: r for r in json.loads((config.RUNS / f"strict_{arm}_dev.json").read_text(encoding="utf-8"))["per_question"]}
        except FileNotFoundError:
            continue
        if qid in a:
            out.append({"arm": arm, "answer": a[qid]["generated_answer"], "gold": a[qid]["ground_truth"],
                        "score": s.get(qid, {}).get("answer_correctness")})
    return out


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>NeuroGraph - graph view</title>
<style>
body{margin:0;font:14px/1.45 system-ui,Segoe UI,sans-serif;display:flex;height:100vh;color:#1b1f24;background:#fff}
#c{flex:1;min-width:0}#p{width:420px;overflow:auto;border-left:1px solid #e3e6ea;padding:16px 18px;background:#fafbfc}
h1{font-size:17px;margin:0 0 4px}h2{font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#59636e;margin:18px 0 6px}
.q{font-size:15px;font-weight:600;margin:6px 0 4px}.muted{color:#59636e;font-size:12px}
.s{padding:6px 8px;border-radius:6px;margin:4px 0;background:#fff;border:1px solid #e3e6ea;cursor:pointer}
.s.on{border-color:#1a7f37;background:#eefbf1}.s b{color:#1a7f37}
.a{background:#fff;border:1px solid #e3e6ea;border-radius:6px;padding:8px;margin:6px 0;white-space:pre-wrap}
.lg span{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 4px 0 10px;vertical-align:-1px}
</style></head><body><canvas id="c"></canvas><div id="p">
<h1>NeuroGraph: what the graph read</h1>
<div class="muted">HydraDB + SelfGraph knowledge graph: __STATS__</div>
<div class="lg muted" style="margin-top:6px"><span style="background:#e8590c"></span>seed entity<span style="background:#1f6feb"></span>reached entity<span style="background:#1a7f37"></span>chosen sentence</div>
<h2>Question</h2><div class="q">__Q__</div>
<h2>Relations matched to the question</h2><div>__FACTS__</div>
<h2>Sentences the graph chose (best first)</h2><div id="sl"></div>
__ANSWERS__
<p class="muted">Drag nodes. Hover for names. Click a sentence to highlight it.</p></div>
<script>
const D=__DATA__;const cv=document.getElementById('c'),cx=cv.getContext('2d');let W,H;
function rs(){W=cv.width=cv.clientWidth*devicePixelRatio;H=cv.height=cv.clientHeight*devicePixelRatio}addEventListener('resize',rs);rs();
const N=D.nodes.map((n,i)=>({...n,x:W/2+Math.cos(i)*200*Math.random(),y:H/2+Math.sin(i)*200*Math.random(),vx:0,vy:0}));
const ix=Object.fromEntries(N.map((n,i)=>[n.id,i]));const L=D.links.map(l=>({...l,a:N[ix[l.s]],b:N[ix[l.t]]}));
const col={seed:'#e8590c',entity:'#1f6feb',sentence:'#1a7f37'};let hi=null,drag=null,hov=null;
function r(n){return (n.kind==='sentence'?9:6+14*Math.sqrt(n.w))*devicePixelRatio}
function step(){for(const a of N){for(const b of N){if(a===b)continue;let dx=a.x-b.x,dy=a.y-b.y,d=Math.hypot(dx,dy)+.1;let f=2600*devicePixelRatio/(d*d);a.vx+=dx/d*f;a.vy+=dy/d*f}
a.vx+=(W/2-a.x)*.002;a.vy+=(H/2-a.y)*.002}
for(const l of L){let dx=l.b.x-l.a.x,dy=l.b.y-l.a.y,d=Math.hypot(dx,dy)+.1,k=(d-(l.kind==='rel'?130:90)*devicePixelRatio)*.01;l.a.vx+=dx/d*k;l.a.vy+=dy/d*k;l.b.vx-=dx/d*k;l.b.vy-=dy/d*k}
for(const n of N){if(n===drag)continue;n.vx*=.82;n.vy*=.82;n.x+=n.vx;n.y+=n.vy}}
function draw(){cx.clearRect(0,0,W,H);cx.font=11*devicePixelRatio+'px system-ui';
for(const l of L){const on=hi&&(l.a.id===hi||l.b.id===hi);cx.strokeStyle=l.kind==='rel'?(on?'#e8590c':'#9aa4ae'):(on?'#1a7f37':'#cfe8d6');cx.lineWidth=(on?2.5:1.2)*devicePixelRatio;cx.beginPath();cx.moveTo(l.a.x,l.a.y);cx.lineTo(l.b.x,l.b.y);cx.stroke();
if(l.kind==='rel'&&l.label){cx.fillStyle='#6e7781';cx.fillText(l.label,(l.a.x+l.b.x)/2+3,(l.a.y+l.b.y)/2-3)}}
for(const n of N){cx.fillStyle=col[n.kind];cx.globalAlpha=hi&&n.id!==hi&&!L.some(l=>(l.a.id===hi&&l.b===n)||(l.b.id===hi&&l.a===n))?.3:1;cx.beginPath();cx.arc(n.x,n.y,r(n),0,7);cx.fill();
cx.fillStyle='#1b1f24';cx.font=(n.kind==='seed'?'600 ':'')+12*devicePixelRatio+'px system-ui';const t=n.kind==='sentence'?n.label:(n.label.length>28?n.label.slice(0,27)+'…':n.label);cx.fillText(t,n.x+r(n)+3,n.y+4)}cx.globalAlpha=1;
if(hov&&hov.kind!=='sentence'){cx.fillStyle='#1b1f24';cx.fillText(hov.label+'  ('+hov.type+')',hov.x+12,hov.y-14)}}
function loop(){step();draw();requestAnimationFrame(loop)}loop();
function at(e){const x=e.offsetX*devicePixelRatio,y=e.offsetY*devicePixelRatio;return N.find(n=>Math.hypot(n.x-x,n.y-y)<r(n)+4)}
cv.onmousedown=e=>{drag=at(e);if(drag){hi=drag.id;mark(drag.id)}};cv.onmouseup=()=>drag=null;
cv.onmousemove=e=>{hov=at(e);if(drag){drag.x=e.offsetX*devicePixelRatio;drag.y=e.offsetY*devicePixelRatio;drag.vx=drag.vy=0}};
const sl=document.getElementById('sl');N.filter(n=>n.kind==='sentence').forEach(n=>{const d=document.createElement('div');d.className='s';d.id='l'+n.id;d.innerHTML='<b>'+n.label+'</b> <span class=muted>'+n.chunk+'</span><br>'+n.text.replace(/</g,'&lt;');d.onclick=()=>{hi=n.id;mark(n.id)};sl.appendChild(d)});
function mark(id){document.querySelectorAll('.s').forEach(x=>x.classList.toggle('on',x.id==='l'+id))}
</script></body></html>"""


def render(view: dict, answers: list[dict]) -> str:
    st = view["stats"]
    stats = (f"{st['entities']:,} entities, {st['relations']:,} relations, {st['sentences']:,} sentences, "
             f"{st['mentions']:,} entity-sentence links")
    facts = "".join(f"<div class='s'>{html.escape(f)}</div>" for f in view["facts"])
    ans = ""
    if answers:
        ans = "<h2>Answers (same LLM, same prompt, same 2,000-token budget)</h2>"
        for a in answers:
            sc = "" if a["score"] is None else f" - score {100 * a['score']:.0f}/100"
            ans += f"<div class='muted'><b>{a['arm']}</b>{sc}</div><div class='a'>{html.escape(a['answer'])}</div>"
        ans += f"<div class='muted'><b>gold answer</b></div><div class='a'>{html.escape(answers[0]['gold'])}</div>"
    return (PAGE.replace("__STATS__", stats).replace("__Q__", html.escape(view["question"]))
            .replace("__FACTS__", facts).replace("__ANSWERS__", ans)
            .replace("__DATA__", json.dumps({"nodes": view["nodes"], "links": view["links"]}).replace("</", "<\\/")))


def main() -> None:
    p = argparse.ArgumentParser(prog="ng.viz")
    p.add_argument("--id")
    p.add_argument("--q")
    p.add_argument("--out", default=str(config.RUNS / "graph_view.html"))
    a = p.parse_args()
    if a.id:
        q = next(x for x in data.questions() if x.id == a.id).question
    elif a.q:
        q = a.q
    else:
        raise SystemExit("give --id or --q")
    view = build(q)
    open(a.out, "w", encoding="utf-8").write(render(view, answers_for(a.id) if a.id else []))
    print(a.out)


if __name__ == "__main__":
    main()
