"""
Build the RAG knowledge base (plan task 17) into knowledge/.

Rules that keep this legally and scientifically clean:
  * Full text is stored ONLY where the licence was read from the source and permits it:
      - Europe PMC articles whose licence is plain CC BY or CC0 (checked twice: API field and the article XML)
      - US government pages (CDC, MedlinePlus topic summaries) under the agency's own public-domain statement
  * Everything else (CC BY-NC, not open access, bot-blocked, third-party copyrighted) is recorded as a
    link only, with the reason. No text is stored for those.
  * Text is copied verbatim from the source (parsed from XML/HTML, never paraphrased), so an answer that
    cites a document is quoting what that document actually says.
  * Each document carries its licence, source URL, attribution line and retrieval date.

Run:  python scripts/build_knowledge_base.py        (needs internet; re-running refreshes the files)
Out:  knowledge/<id>.md, knowledge/manifest.json, knowledge/SOURCES.md
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings  # noqa: E402

KB_DIR = settings.BASE_DIR / "knowledge"
UA = {"User-Agent": "NeuroSense-research-prototype/0.1 (educational, non-commercial)"}  # no personal contact details
XLINK = "{http://www.w3.org/1999/xlink}href"
MIN_CHARS = 2000  # a shorter result means the parser missed the body
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"


GOV_POLICIES = {
    "cdc": {
        "licence": "Public domain (US government work), per CDC policy",
        "licence_url": "https://www.cdc.gov/other/agencymaterials.html",
        "quote": "Most of the information on the CDC and ATSDR websites is not subject to copyright, is in the public domain, and may be freely used or reproduced without obtaining copyright permission.",
        "attribution": "Source: Centers for Disease Control and Prevention (CDC).",
    },
    "medlineplus": {
        "licence": "Public domain (US government work), per MedlinePlus policy",
        "licence_url": "https://medlineplus.gov/about/using/usingcontent/",
        "quote": "MedlinePlus information that is in the public domain includes the following areas: ... Summaries on health topic pages",
        "attribution": "Source: MedlinePlus, National Library of Medicine.",
    },
}

# ---- what goes in --------------------------------------------------------------------------------------
FULL_TEXT = [
    {"id": "cdc-stroke-treatment", "kind": "cdc", "publisher": "CDC",
     "url": "https://www.cdc.gov/stroke/treatment/index.html", "topic": "stroke treatment and rehabilitation overview"},
    {"id": "medlineplus-stroke-rehabilitation", "kind": "medlineplus", "publisher": "MedlinePlus (NLM)",
     "url": "https://medlineplus.gov/strokerehabilitation.html", "topic": "what stroke rehabilitation is and when it starts"},
    {"id": "pmc3659508", "kind": "epmc", "pmcid": "PMC3659508", "topic": "poststroke motor recovery and neural plasticity"},
    {"id": "pmc4670869", "kind": "epmc", "pmcid": "PMC4670869", "topic": "physical exercise, neuroplasticity and motor recovery"},
    {"id": "pmc9867345", "kind": "epmc", "pmcid": "PMC9867345", "topic": "post-stroke rehabilitation challenges and new approaches"},
    {"id": "pmc10451271", "kind": "epmc", "pmcid": "PMC10451271", "topic": "plasticity changes with robotic motor rehabilitation"},
    {"id": "pmc12442928", "kind": "epmc", "pmcid": "PMC12442928", "topic": "interventions for neural plasticity in stroke recovery"},
    {"id": "pmc13525498", "kind": "epmc", "pmcid": "PMC13525498", "topic": "effectiveness of physiotherapy interventions for motor rehabilitation"},
]

LINK_ONLY = [
    {"id": "ninds-post-stroke-rehabilitation", "title": "Post-Stroke Rehabilitation Fact Sheet", "publisher": "NINDS (NIH)",
     "url": "https://www.ninds.nih.gov/health-information/patient-caregiver-education/fact-sheets/post-stroke-rehabilitation-fact-sheet",
     "reason": "The site refuses scripted downloads (HTTP 403) and the block is not bypassed. Read it in a browser."},
    {"id": "medlineplus-recovering-after-stroke", "title": "Recovering after stroke (Medical Encyclopedia)", "publisher": "MedlinePlus / A.D.A.M.",
     "url": "https://medlineplus.gov/ency/article/007419.htm",
     "reason": "Medical Encyclopedia articles are A.D.A.M. copyrighted material, not public domain."},
    {"id": "pmc4886719", "title": "Neuroplasticity in the context of motor rehabilitation after stroke", "publisher": "Nature Reviews Neurology",
     "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4886719/", "reason": "Not an open-access licence (no reuse licence granted)."},
    {"id": "pmc13447379", "title": "Neuroplasticity After Stroke: Clinical Evidence and Its Implication for Effective Rehabilitation Strategies",
     "publisher": "Brain & NeuroRehabilitation", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13447379/",
     "reason": "CC BY-NC: non-commercial only, so the text is not copied into a product corpus."},
    {"id": "pmc13315546", "title": "Harnessing Neuroplasticity: The Role of Priming in Enhancing Post Stroke Motor Function",
     "publisher": "Restorative Neurology and Neuroscience", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC13315546/",
     "reason": "CC BY-NC: non-commercial only, so the text is not copied into a product corpus."},
]


# ---- helpers -------------------------------------------------------------------------------------------
def fetch(url: str) -> bytes:
    last: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):  # not transient, and a 403 is a deliberate block
                raise
            last = e
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"gave up on {url}: {last}")


def clean(text: str) -> str:
    text = text.replace("​", "").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def front_matter(meta: dict) -> str:
    lines = ["---"] + [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in meta.items()] + ["---", ""]
    return "\n".join(lines)


# ---- Europe PMC (JATS XML) -----------------------------------------------------------------------------
def jats_text(el: etree._Element) -> str:
    return clean("".join(el.itertext()))


def render_sec(sec: etree._Element, depth: int, out: list[str]) -> None:
    for child in sec:
        tag = etree.QName(child).localname
        if tag == "title":
            out += [f"{'#' * min(depth + 1, 6)} {jats_text(child)}", ""]
        elif tag == "p":
            t = jats_text(child)
            if t:
                out += [t, ""]
        elif tag == "list":
            for item in child.iter("list-item"):
                t = jats_text(item)
                if t:
                    out.append(f"- {t}")
            out.append("")
        elif tag == "sec":
            render_sec(child, depth + 1, out)
        # fig, table-wrap, boxed-text, disp-formula, supplementary-material are deliberately omitted


ALI_REF = "{http://www.niso.org/schemas/ali/1.0/}license_ref"
RESTRICTIVE = re.compile(r"non-?\s?commercial|no-?\s?deriv|share-?\s?alike|by-(nc|nd|sa)\b", re.I)
CC_URL = re.compile(r"creativecommons\.org/(licenses/by/\d\.\d|publicdomain/zero/[\d.]+)/?", re.I)
CC_TEXT = re.compile(r"Creative Commons Attribution[^.\n]{0,80}?(\d\.\d)", re.I)


def find_licence(xml: etree._Element, pmcid: str) -> tuple[str, str]:
    """Return (licence_url, how it was stated). Raises unless the XML itself grants plain CC BY or CC0."""
    parts: list[str] = []
    for lic in xml.iter("license"):
        parts += [jats_text(lic), lic.get(XLINK) or ""]
    parts += [jats_text(r) for r in xml.iter(ALI_REF)]
    parts += [e.get(XLINK) or "" for e in xml.iter("ext-link") if "creativecommons.org" in (e.get(XLINK) or "")]
    blob = " ".join(parts)
    if RESTRICTIVE.search(blob):
        raise RuntimeError(f"{pmcid}: article XML mentions a restrictive Creative Commons variant")
    m = CC_URL.search(blob)
    if m:
        return "https://" + m.group(0).rstrip("/") + "/", "licence link in the article XML"
    m = CC_TEXT.search(blob)
    if m:
        return f"https://creativecommons.org/licenses/by/{m.group(1)}/", f"licence stated in words in the article XML: \"{m.group(0).strip()}\""
    raise RuntimeError(f"{pmcid}: article XML does not state a plain CC BY / CC0 licence")


def build_epmc(src: dict) -> tuple[dict, str]:
    pmcid = src["pmcid"]
    meta_url = f"{EPMC}/search?" + urllib.parse.urlencode({"query": f"PMCID:{pmcid}", "resultType": "core", "format": "json"})
    results = json.loads(fetch(meta_url))["resultList"]["result"]
    if not results:
        raise RuntimeError(f"{pmcid} not found in Europe PMC")
    api = results[0]
    api_licence = (api.get("license") or "").lower()
    if api_licence not in ("cc by", "cc0"):
        raise RuntimeError(f"{pmcid}: API licence is {api_licence!r}, not plain CC BY / CC0")

    xml = etree.fromstring(fetch(f"{EPMC}/{pmcid}/fullTextXML"))
    licence_url, how_stated = find_licence(xml, pmcid)

    title = jats_text(xml.find(".//article-meta//article-title"))
    journal = jats_text(xml.find(".//journal-meta//journal-title")) if xml.find(".//journal-meta//journal-title") is not None else api.get("journalTitle", "")
    doi_el = xml.find(".//article-meta/article-id[@pub-id-type='doi']")
    authors = []
    for c in xml.findall(".//article-meta//contrib[@contrib-type='author']"):
        sn, gn = c.findtext(".//surname"), c.findtext(".//given-names")
        if sn:
            authors.append(f"{sn} {gn[0]}" if gn else sn)
    body: list[str] = []
    abstract = xml.find(".//article-meta/abstract")
    if abstract is not None:
        body += ["## Abstract", ""]
        render_sec(abstract, 1, body)
    main = xml.find(".//body")
    if main is not None:
        render_sec(main, 1, body)
    text = "\n".join(body).strip()
    year = api.get("pubYear", "")
    cite = f"{', '.join(authors[:3])}{' et al.' if len(authors) > 3 else ''} ({year}). {title}. {journal}."
    meta = {
        "id": src["id"], "title": title, "storage": "full_text", "source_type": "journal_article",
        "publisher": journal, "year": year, "authors": authors[:6] + (["et al."] if len(authors) > 6 else []),
        "doi": doi_el.text if doi_el is not None else api.get("doi", ""), "pmcid": pmcid,
        "source_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
        "licence": api.get("license", "").upper(), "licence_url": licence_url,
        "licence_check": f"Europe PMC licence field says plain CC BY; the article XML agrees ({how_stated})",
        "attribution": f"{cite} Licensed CC BY. Text reproduced verbatim; figures, tables and formulas omitted.",
        "topic": src["topic"], "retrieved": date.today().isoformat(),
    }
    return meta, text


# ---- government pages ----------------------------------------------------------------------------------
def render_html_block(root, out: list[str], stop_at: str | None = None) -> None:
    # Footnote markers ("2 3") would read as part of the sentence. CDC wraps them in span.cdc-references-cite.
    for marker in root.select("sup, span.cdc-references-cite, a[aria-label^='Reference link']"):
        marker.decompose()
    for br in root.find_all("br"):
        br.replace_with(" ")
    in_list = False
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        if el.name == "p" and el.find_parent("li"):
            continue  # already part of its list item
        t = clean(el.get_text(""))  # no separator: inline links must not gain a space before punctuation
        if not t:
            continue
        if el.name != "li" and in_list:
            out.append("")
            in_list = False
        if el.name in ("h1", "h2", "h3", "h4"):
            if stop_at and el.name == "h2" and t.lower() == stop_at:
                return
            if el.name == "h2" and t.lower() == "on this page":
                continue
            out += [f"{'#' * int(el.name[1])} {t}", ""]
        elif el.name == "li":
            if el.find_parent("nav") is None:
                out.append(f"- {t}")
                in_list = True
        else:
            out += [t, ""]
    if in_list:
        out.append("")


def build_gov(src: dict) -> tuple[dict, str]:
    policy = GOV_POLICIES[src["kind"]]
    soup = BeautifulSoup(fetch(src["url"]), "lxml")  # bytes, so the page's own charset is honoured
    for t in soup(["script", "style", "nav", "footer", "header", "aside"]):
        t.decompose()
    if src["kind"] == "cdc":
        root = soup.select_one("main")
        stop = "resources"
        page_text = root.get_text(" ") if root else ""
        if "©" in page_text or re.search(r"\bcopyright\b", page_text, re.I):
            raise RuntimeError(f"{src['id']}: page carries a copyright notice; policy exception may apply")
    else:
        root = soup.select_one("#topic-summary")
        stop = None
    if root is None:
        raise RuntimeError(f"{src['id']}: content container not found; page layout changed")
    title = clean(soup.select_one("h1").get_text(" ", strip=True)) if soup.select_one("h1") else src["id"]
    out: list[str] = []
    render_html_block(root, out, stop)
    text = "\n".join(out).strip()
    meta = {
        "id": src["id"], "title": title, "storage": "full_text", "source_type": "government_web_page",
        "publisher": src["publisher"], "year": "", "authors": [], "doi": "", "pmcid": "",
        "source_url": src["url"], "licence": policy["licence"], "licence_url": policy["licence_url"],
        "licence_check": "Agency policy quoted: " + policy["quote"],
        "attribution": policy["attribution"], "topic": src["topic"], "retrieved": date.today().isoformat(),
    }
    return meta, text


# ---- first-party: what this app prescribes -------------------------------------------------------------
def build_first_party() -> tuple[dict, str]:
    """Generated from the recommender's own tables so the document can never drift from the code."""
    import rehab_recommender as rr

    def name(gesture_id: str) -> str:
        return gesture_id.replace("_", " ")

    lines = [
        "# How RehabTwin chooses exercises", "",
        "These are the project team's own design notes, describing what the software does. They are not clinical "
        "guidance and have not been reviewed by a clinician. For why task-specific, repetitive practice is used, see "
        "the cited research documents in this knowledge base.", "",
        "## Steps", "",
        "1. A head CT slice is checked to look like a CT image, then a model labels it Hemorrhagic, Ischemic or Normal. "
        "The label is a research-prototype result, not a diagnosis.",
        "2. A rule-based step estimates the brain region involved from the scan.",
        "3. A rehab model trained on synthetic sessions picks one exercise plan (below) from the stroke type, region, "
        "severity measures and past sessions.",
        "4. A second model suggests the difficulty (easy, medium or hard) for the next session.",
        "5. A safety rule then adjusts difficulty using the webcam mood estimate from the last session: high strain "
        f"(at or above {rr.FRUSTRATED_AT * 100:.0f}%) lowers difficulty by one level, and moderate strain "
        f"(at or above {rr.STRAINED_AT * 100:.0f}%) stops difficulty from increasing.", "",
        "The difficulty model was trained on synthetic sessions in which difficulty rises one level when the average "
        "pose match is above 70% (from the third session on) and falls one level when it is below 40%. Real session "
        "data is logged for retraining, but the current models have not learned from real patients.", "",
        "## Exercise plans", "",
    ]
    for plan_id, p in rr.PLAN_POOLS.items():
        anchors = ", ".join(name(a) for a in p["anchors"]) or "none"
        lines += [
            f"### {p['label']} (`{plan_id}`)", "",
            f"Design note (unreviewed): {p['description']}", "",
            f"- Always included: {anchors}",
            f"- Exercise pool: {', '.join(name(g) for g in p['pool'])}",
            f"- Typical session size: about {p['target']} exercises, more when the scan shows high severity, large "
            "lesion coverage or many affected zones.", "",
        ]
    text = "\n".join(lines).strip()
    meta = {
        "id": "rehabtwin-exercise-plans", "title": "How RehabTwin chooses exercises", "storage": "full_text",
        "source_type": "first_party", "publisher": "RehabTwin project team", "year": str(date.today().year),
        "authors": [], "doi": "", "pmcid": "", "source_url": "", "licence": "Project's own text",
        "licence_url": "", "licence_check": "Generated from rehab_recommender.py; not third-party material",
        "attribution": "RehabTwin project team design notes. Not clinical guidance.",
        "topic": "what the app prescribes and how difficulty is adjusted", "retrieved": date.today().isoformat(),
    }
    return meta, text


# ---- orchestration -------------------------------------------------------------------------------------
def main() -> int:
    KB_DIR.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    failures: list[str] = []
    for src in FULL_TEXT:
        try:
            meta, text = build_epmc(src) if src["kind"] == "epmc" else build_gov(src)
            if len(text) < MIN_CHARS:
                raise RuntimeError(f"only {len(text)} characters extracted (expected >= {MIN_CHARS})")
            (KB_DIR / f"{src['id']}.md").write_text(front_matter(meta) + text + "\n", encoding="utf-8", newline="\n")
            manifest.append({**meta, "characters": len(text)})
            print(f"[kb] stored {src['id']:<36} {len(text):>7} chars  {meta['licence']}")
        except urllib.error.HTTPError as e:
            failures.append(f"{src['id']}: HTTP {e.code}")
            print(f"[kb] FAILED {src['id']}: HTTP {e.code}")
        except Exception as e:
            failures.append(f"{src['id']}: {e}")
            print(f"[kb] FAILED {src['id']}: {e}")
        time.sleep(1.0)  # be polite to the servers

    meta, text = build_first_party()
    (KB_DIR / f"{meta['id']}.md").write_text(front_matter(meta) + text + "\n", encoding="utf-8", newline="\n")
    manifest.append({**meta, "characters": len(text)})
    print(f"[kb] stored {meta['id']:<36} {len(text):>7} chars  {meta['licence']}")

    for src in LINK_ONLY:
        manifest.append({
            "id": src["id"], "title": src["title"], "storage": "link_only", "publisher": src["publisher"],
            "source_url": src["url"], "reason": src["reason"], "retrieved": date.today().isoformat(),
        })

    (KB_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    write_sources_md(manifest)
    print(f"[kb] {sum(1 for m in manifest if m['storage'] == 'full_text')} documents stored, "
          f"{sum(1 for m in manifest if m['storage'] == 'link_only')} link-only, {len(failures)} failed")
    for f in failures:
        print("   -", f)
    return 1 if failures else 0


def write_sources_md(manifest: list[dict]) -> None:
    lines = [
        "# Knowledge base sources", "",
        "Generated by `scripts/build_knowledge_base.py`. Text is copied verbatim; nothing is paraphrased.",
        "Documents marked *link only* are NOT stored: read them at the source.", "",
        "| ID | Title | Publisher | Licence / status | Source |", "|---|---|---|---|---|",
    ]
    for m in manifest:
        status = m.get("licence") if m["storage"] == "full_text" else f"link only: {m['reason']}"
        title = m["title"].replace("|", "/")
        link = f"[link]({m['source_url']})" if m.get("source_url") else "project file"
        lines.append(f"| `{m['id']}` | {title} | {m.get('publisher', '')} | {status} | {link} |")
    lines += ["", "Attribution lines for stored documents are in each file's front matter (`attribution`).", ""]
    (KB_DIR / "SOURCES.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
