from ng import data


def test_dev_split_is_fixed_and_disjoint():
    ids = [f"Medical-{i}" for i in range(3000)]
    dev = {i for i in ids if data.in_dev(i)}
    assert 0.12 < len(dev) / len(ids) < 0.18
    assert dev == {i for i in ids if data.in_dev(i)}  # deterministic
