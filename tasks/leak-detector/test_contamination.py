from solution import contamination


def test_empty_eval_set():
    assert contamination(["a b c"], [], n=2) == 0.0


def test_exact_overlap_is_detected():
    train = ["the quick brown fox jumps over"]
    evalset = ["the quick brown fox jumps over"]
    assert contamination(train, evalset, n=4) == 1.0


def test_no_overlap():
    train = ["alpha beta gamma delta"]
    evalset = ["one two three four"]
    assert contamination(train, evalset, n=2) == 0.0


def test_partial_overlap_fraction():
    train = ["a b c d"]
    evalset = ["a b c d", "x y z w"]
    assert contamination(train, evalset, n=3) == 0.5


def test_items_shorter_than_n_are_clean():
    train = ["a b c d e f g h"]
    evalset = ["a b c"]
    assert contamination(train, evalset, n=8) == 0.0


def test_overlap_must_be_contiguous():
    train = ["a b c d"]
    evalset = ["a b z c d"]
    assert contamination(train, evalset, n=3) == 0.0
