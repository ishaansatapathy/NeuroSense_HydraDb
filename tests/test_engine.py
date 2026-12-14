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


def test_report_text_is_masked_before_it_reaches_the_engine():
    docs, labels = report_docs([{"name": "MRI brain", "day": 2, "text": "UHID 99812 call +91 98765 43210. Infarct."}])
    assert "98765" not in docs[0].text and "99812" not in docs[0].text
    assert "Infarct." in docs[0].text
    assert labels["report-00"] == "Patient record: MRI brain, day 2"
    assert mask("no identifiers here") == "no identifiers here"
