"""
Offline checks on the RAG knowledge base: licences, structure, text quality, and that the generated
first-party document still matches the code. No network access.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "knowledge"
MANIFEST = KB / "manifest.json"
pytestmark = pytest.mark.skipif(not MANIFEST.exists(), reason="knowledge base not built")


def _load_builder():
    spec = importlib.util.spec_from_file_location("kb_builder", ROOT / "scripts" / "build_knowledge_base.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


builder = _load_builder()
manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else []
stored = [m for m in manifest if m["storage"] == "full_text"]
link_only = [m for m in manifest if m["storage"] == "link_only"]


def split_doc(path: Path) -> tuple[dict, str]:
    raw = path.read_text(encoding="utf-8")
    head, body = raw.split("\n---\n", 1)
    meta = {}
    for line in head.splitlines()[1:]:
        k, v = line.split(": ", 1)
        meta[k] = json.loads(v)
    return meta, body


# ---- structure ------------------------------------------------------------------------------------
def test_ids_are_unique():
    ids = [m["id"] for m in manifest]
    assert len(ids) == len(set(ids))


def test_every_stored_document_has_a_file_and_nothing_else_does():
    on_disk = {p.stem for p in KB.glob("*.md")} - {"SOURCES"}
    assert on_disk == {m["id"] for m in stored}


def test_link_only_entries_store_no_text_and_explain_why():
    for m in link_only:
        assert not (KB / f"{m['id']}.md").exists(), m["id"]
        assert m["reason"] and m["source_url"].startswith("https://"), m["id"]


def test_sources_md_lists_every_document():
    text = (KB / "SOURCES.md").read_text(encoding="utf-8")
    for m in manifest:
        assert f"`{m['id']}`" in text


REQUIRED = {"id", "title", "storage", "source_type", "publisher", "licence", "attribution", "retrieved", "topic"}


@pytest.mark.parametrize("m", stored, ids=lambda m: m["id"])
def test_front_matter_is_complete(m):
    meta, body = split_doc(KB / f"{m['id']}.md")
    assert REQUIRED <= set(meta)
    assert meta["id"] == m["id"] and meta["attribution"].strip()
    assert len(body.strip()) >= 2000


# ---- licences -------------------------------------------------------------------------------------
@pytest.mark.parametrize("m", stored, ids=lambda m: m["id"])
def test_only_permissive_licences_are_stored(m):
    meta, _ = split_doc(KB / f"{m['id']}.md")
    lic = meta["licence"]
    if meta["source_type"] == "first_party":
        assert lic == "Project's own text"
    elif meta["source_type"] == "government_web_page":
        assert lic.startswith("Public domain") and meta["licence_url"].startswith("https://")
        assert "public domain" in meta["licence_check"].lower()
    else:
        assert lic in ("CC BY", "CC0")
        assert builder.CC_URL.search(meta["licence_url"]), meta["licence_url"]
    assert not re.search(r"\b(NC|ND|SA)\b|non-?commercial|share-?alike", lic + meta["licence_url"], re.I)


def test_restrictive_papers_are_link_only():
    ids = {m["id"] for m in link_only}
    assert {"pmc13447379", "pmc13315546"} <= ids  # CC BY-NC
    assert not ({"pmc13447379", "pmc13315546", "pmc4886719"} & {m["id"] for m in stored})


# ---- text quality ---------------------------------------------------------------------------------
@pytest.mark.parametrize("m", stored, ids=lambda m: m["id"])
def test_no_encoding_damage_or_markup_residue(m):
    _, body = split_doc(KB / f"{m['id']}.md")
    assert "�" not in body and "�" not in body
    assert not re.search(r"\s[,.;:]\s", body)  # no " , " from inline links


@pytest.mark.parametrize("m", [m for m in stored if m["source_type"] == "government_web_page"], ids=lambda m: m["id"])
def test_government_pages_have_no_footnote_residue(m):
    _, body = split_doc(KB / f"{m['id']}.md")
    assert not re.search(r"[a-z]\.\d{1,2}(\s|$)", body)


def test_cdc_resources_section_is_excluded():
    _, body = split_doc(KB / "cdc-stroke-treatment.md")
    assert "## Resources" not in body and "## On This Page" not in body


# ---- first-party document must track the code -----------------------------------------------------
def test_first_party_document_matches_the_code():
    meta, body = split_doc(KB / "rehabtwin-exercise-plans.md")
    fresh_meta, fresh_text = builder.build_first_party()
    assert body.strip() == fresh_text.strip(), "rehab_recommender changed: re-run scripts/build_knowledge_base.py"
    import rehab_recommender as rr

    for plan_id in rr.PLAN_POOLS:
        assert f"`{plan_id}`" in body


# ---- licence parser -------------------------------------------------------------------------------
def _xml(permissions: str) -> etree._Element:
    return etree.fromstring(
        f'<article xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:ali="http://www.niso.org/schemas/ali/1.0/">'
        f"<front><article-meta><permissions>{permissions}</permissions></article-meta></front></article>"
    )


def test_licence_from_link():
    url, how = builder.find_licence(
        _xml('<license xlink:href="https://creativecommons.org/licenses/by/4.0/"><license-p>x</license-p></license>'), "T"
    )
    assert url == "https://creativecommons.org/licenses/by/4.0/" and "link" in how


def test_licence_from_ali_reference():
    url, _ = builder.find_licence(
        _xml("<license><ali:license_ref>https://creativecommons.org/licenses/by/3.0/</ali:license_ref></license>"), "T"
    )
    assert url == "https://creativecommons.org/licenses/by/3.0/"


def test_licence_stated_only_in_words():
    xml = _xml("<license><license-p>This is an open access article distributed under the Creative Commons Attribution License CC-BY 4.0., which permits use.</license-p></license>")
    url, how = builder.find_licence(xml, "T")
    assert url.endswith("/by/4.0/") and "words" in how


def test_cc0_is_accepted():
    url, _ = builder.find_licence(_xml('<license xlink:href="https://creativecommons.org/publicdomain/zero/1.0/"/>'), "T")
    assert "zero" in url


@pytest.mark.parametrize(
    "permissions",
    [
        '<license xlink:href="https://creativecommons.org/licenses/by-nc/4.0/"/>',
        "<license><license-p>Creative Commons Attribution-NonCommercial 4.0 International License</license-p></license>",
        "<license><license-p>Creative Commons Attribution-ShareAlike 4.0</license-p></license>",
        "<license><license-p>Creative Commons Attribution-NoDerivatives 4.0</license-p></license>",
        "<license><license-p>All rights reserved.</license-p></license>",
        "",
    ],
)
def test_restrictive_or_missing_licences_are_refused(permissions):
    with pytest.raises(RuntimeError):
        builder.find_licence(_xml(permissions), "T")


# ---- HTML cleaning --------------------------------------------------------------------------------
def test_html_footnotes_links_and_lists_render_cleanly():
    html = """<main><h1>T</h1><p>Call <a href="#">911</a>, now.<span class="cdc-references-cite"><a aria-label="Reference link 1">1</a></span>
    Next<sup>2</sup> sentence.</p><ul><li>one</li><li><p>two</p></li></ul><h2>After</h2><p>x</p>
    <h2>Resources</h2><p>skip me</p></main>"""
    out: list[str] = []
    builder.render_html_block(BeautifulSoup(html, "lxml").select_one("main"), out, stop_at="resources")
    text = "\n".join(out)
    assert "Call 911, now." in text and "Next sentence." in text
    assert "- one\n- two\n\n## After" in text
    assert text.count("two") == 1 and "skip me" not in text
