from rehab import kb
from rehab.ask import language
from rehab.engine import kb_docs, mask, report_docs


def test_answer_language():
    assert language("Why do I have to do the shoulder exercise?") == "English"
    assert language("Kya mujhe roz chalna chahiye?").startswith("Hinglish")
    assert language("क्या मुझे रोज़ चलना चाहिए?").startswith("Hindi")


def test_kb_cards_name_what_they_link_to():
    docs = {d.id: d.text for d in kb_docs()}
    x = kb.EXERCISES["ex:open_hand"]
    card = docs["exercise:open-hand"]
    assert x["name"] in card
    for imp in x["targets"]:
        assert kb.IMPAIRMENTS[imp][0] in card           # the mention edge exercise card -> impairment entity
    for ev in x["evidence"]:
        assert kb.EVIDENCE[ev]["title"] in card
    assert len(docs) == sum(map(len, (kb.EXERCISES, kb.EVIDENCE, kb.PRECAUTIONS, kb.IMPAIRMENTS, kb.MEASUREMENTS,
                                      kb.LESION_SITES)))


def test_refusal_pattern_in_three_languages():
    from ng.answer import REFUSAL

    assert REFUSAL.search("The context does not cover this question.")
    assert REFUSAL.search("Context mein roz chalne ki koi specific salah nahi di gayi hai.")
    assert REFUSAL.search("संदर्भ में इस बारे में कोई जानकारी नहीं है।")
    assert not REFUSAL.search("Do not do overhead exercises because of shoulder pain [5].")


def test_engine_end_to_end_on_the_knowledge_base():
    """The product build (whole cards) on the KB alone: a multi-hop question finds the cards that link to the study."""
    from ng.factgraph import Corpus
    from rehab import graph
    from rehab.engine import build

    kbf = graph.kb_facts()
    ents = [{"id": e["id"], "name": e["name"], "type": e["type"]} for e in kbf["entities"]]
    rels = [(r["from_entity"], r["to_entity"], r["type"]) for r in kbf["relations"]]
    g = build(Corpus(kb_docs(), ents, rels))
    assert len(g.units) == len(kb_docs())                     # every card is one unit
    got = [p["id"] for p in g.fusion("Which exercises are supported by the Big CACTUS trial?", 600, "rrf").passages]
    assert "exercise:word-finding" in got


def test_verifier_flags_a_claim_the_cited_item_does_not_make():
    from rehab import verify

    cards = {d.id: d.text for d in kb_docs()}
    items = [{"n": 7, "text": cards["exercise:word-finding"]}, {"n": 10, "text": cards["exercise:mirror"]}]
    rows = verify.check("The Big CACTUS trial supports picture naming practice and mirror practice [7]. "
                        "Mirror practice targets weak hand opening [10]. Ask your therapist which words to use.", items)
    assert [r["status"] for r in rows] == ["unsupported", "supported", "plain"]
    assert rows[0]["missing"] == ["Mirror practice"]
    assert verify.check("Mirror practice helps weak grasp.", items)[0]["status"] == "uncited"


def test_report_text_is_masked_before_it_reaches_the_engine():
    docs, labels = report_docs([{"name": "MRI brain", "day": 2, "text": "UHID 99812 call +91 98765 43210. Infarct."}])
    assert "98765" not in docs[0].text and "99812" not in docs[0].text
    assert "Infarct." in docs[0].text
    assert labels["report-00"] == "Patient record: MRI brain, day 2"
    assert mask("no identifiers here") == "no identifiers here"
