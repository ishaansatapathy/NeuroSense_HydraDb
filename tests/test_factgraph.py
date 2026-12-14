from ng.chunks import Chunk
from ng.factgraph import split_units


def test_split_units_joins_fragments_and_dedupes_overlap():
    a = Chunk("c1", "Types of cancer Most ovarian cancers start in the epithelium of the ovary. Surgery is the main "
                    "treatment for early stage disease in most people.")
    b = Chunk("c2", "Surgery is the main treatment for early stage disease in most people. Chemo may follow "
                    "surgery when the cancer has spread beyond the ovary.")
    units = split_units([a, b])
    texts = [u.text for u in units]
    assert texts[0].startswith("Types of cancer Most ovarian")          # short heading joined, not its own unit
    assert sum(t.startswith("Surgery is the main") for t in texts) == 1  # the overlap sentence is kept once
    assert units[-1].chunk == "c2" and units[-1].text.startswith("Chemo")
