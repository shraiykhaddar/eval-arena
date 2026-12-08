import pytest
from solution import Ledger

UNITS = {"USD": 2, "JPY": 0, "BHD": 3}


def L():
    return Ledger(dict(UNITS))


# --- formatting -----------------------------------------------------------


def test_unknown_account_is_zero_usd():
    assert L().balance("nope", "USD") == "0.00"


def test_zero_formats_per_currency():
    led = L()
    assert led.balance("a", "JPY") == "0"
    assert led.balance("a", "BHD") == "0.000"


def test_simple_transfer():
    led = L()
    assert led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")]) is True
    assert led.balance("a", "USD") == "10.00"
    assert led.balance("b", "USD") == "-10.00"


# --- validation -----------------------------------------------------------


def test_unbalanced_raises():
    with pytest.raises(ValueError):
        L().apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-9.00")])


def test_unbalanced_checked_before_rounding():
    # These round to 0.01 and -0.01 but do not sum to zero unrounded.
    with pytest.raises(ValueError):
        L().apply("t1", [("a", "USD", "0.014"), ("b", "USD", "-0.012")])


def test_failed_apply_leaves_no_trace():
    led = L()
    with pytest.raises(ValueError):
        led.apply("t1", [("a", "USD", "1.00"), ("b", "USD", "-2.00")])
    assert led.balance("a", "USD") == "0.00"
    assert led.apply("t1", [("a", "USD", "5.00"), ("b", "USD", "-5.00")]) is True


# --- banker's rounding ----------------------------------------------------


def test_half_to_even_rounds_down_on_even():
    led = L()
    led.apply("t1", [("a", "USD", "0.125"), ("b", "USD", "-0.125")])
    assert led.balance("a", "USD") == "0.12"


def test_half_to_even_rounds_up_on_odd():
    led = L()
    led.apply("t1", [("a", "USD", "0.135"), ("b", "USD", "-0.135")])
    assert led.balance("a", "USD") == "0.14"


def test_jpy_has_no_decimals():
    led = L()
    led.apply("t1", [("a", "JPY", "100.5"), ("b", "JPY", "-100.5")])
    assert led.balance("a", "JPY") == "100"


def test_bhd_has_three_decimals():
    led = L()
    led.apply("t1", [("a", "BHD", "1.2345"), ("b", "BHD", "-1.2345")])
    assert led.balance("a", "BHD") == "1.234"


# --- the rounding residual ------------------------------------------------


def test_three_way_split_creates_rounding_residual():
    led = L()
    led.apply(
        "t1",
        [
            ("a", "USD", "-0.10"),
            ("b", "USD", "0.033"),
            ("c", "USD", "0.033"),
            ("d", "USD", "0.034"),
        ],
    )
    assert led.balance("b", "USD") == "0.03"
    assert led.balance("c", "USD") == "0.03"
    assert led.balance("d", "USD") == "0.03"
    assert led.balance("ROUNDING", "USD") == "0.01"


def test_zero_sum_invariant_holds_across_all_accounts():
    led = L()
    led.apply(
        "t1",
        [
            ("a", "USD", "-1.00"),
            ("b", "USD", "0.3333"),
            ("c", "USD", "0.3333"),
            ("d", "USD", "0.3334"),
        ],
    )
    accounts = ["a", "b", "c", "d", "ROUNDING"]
    total = sum(float(led.balance(x, "USD")) for x in accounts)
    assert abs(total) < 1e-9


def test_no_residual_when_rounding_is_exact():
    led = L()
    led.apply("t1", [("a", "USD", "2.50"), ("b", "USD", "-2.50")])
    assert led.balance("ROUNDING", "USD") == "0.00"


def test_residual_is_per_currency():
    led = L()
    led.apply(
        "t1",
        [
            ("a", "USD", "-0.10"),
            ("b", "USD", "0.033"),
            ("c", "USD", "0.033"),
            ("d", "USD", "0.034"),
            ("e", "JPY", "5"),
            ("f", "JPY", "-5"),
        ],
    )
    assert led.balance("ROUNDING", "USD") == "0.01"
    assert led.balance("ROUNDING", "JPY") == "0"


# --- idempotency ----------------------------------------------------------


def test_replay_is_a_noop():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")]) is False
    assert led.balance("a", "USD") == "10.00"


def test_replay_with_different_entries_still_noop():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.apply("t1", [("a", "USD", "99.00"), ("b", "USD", "-99.00")]) is False
    assert led.balance("a", "USD") == "10.00"


# --- reversal -------------------------------------------------------------


def test_reverse_restores_zero():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.reverse("t1") is True
    assert led.balance("a", "USD") == "0.00"
    assert led.balance("b", "USD") == "0.00"


def test_reverse_negates_the_rounding_entry_too():
    led = L()
    led.apply(
        "t1",
        [
            ("a", "USD", "-0.10"),
            ("b", "USD", "0.033"),
            ("c", "USD", "0.033"),
            ("d", "USD", "0.034"),
        ],
    )
    led.reverse("t1")
    assert led.balance("ROUNDING", "USD") == "0.00"


def test_double_reverse_rejected():
    led = L()
    led.apply("t1", [("a", "USD", "1.00"), ("b", "USD", "-1.00")])
    assert led.reverse("t1") is True
    assert led.reverse("t1") is False
    assert led.balance("a", "USD") == "0.00"


def test_reversing_a_reversal_rejected():
    led = L()
    led.apply("t1", [("a", "USD", "1.00"), ("b", "USD", "-1.00")])
    led.reverse("t1")
    assert led.reverse("t1:rev") is False


def test_reverse_unknown_txn():
    assert L().reverse("nope") is False


def test_reversal_id_is_taken():
    led = L()
    led.apply("t1", [("a", "USD", "1.00"), ("b", "USD", "-1.00")])
    led.reverse("t1")
    assert led.apply("t1:rev", [("a", "USD", "5.00"), ("b", "USD", "-5.00")]) is False


# --- point in time --------------------------------------------------------


def test_balance_at_zero_is_empty():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.balance_at("a", "USD", 0) == "0.00"


def test_balance_at_counts_reversals_as_steps():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    led.apply("t2", [("a", "USD", "5.00"), ("b", "USD", "-5.00")])
    led.reverse("t1")
    assert led.balance_at("a", "USD", 1) == "10.00"
    assert led.balance_at("a", "USD", 2) == "15.00"
    assert led.balance_at("a", "USD", 3) == "5.00"


def test_balance_at_ignores_failed_applies():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])  # no-op
    led.apply("t2", [("a", "USD", "1.00"), ("b", "USD", "-1.00")])
    assert led.balance_at("a", "USD", 2) == "11.00"


def test_balance_at_beyond_end_is_current():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.balance_at("a", "USD", 99) == "10.00"


# --- reconcile ------------------------------------------------------------


def test_reconcile_all_matching():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.reconcile({"a|USD": "10.00", "b|USD": "-10.00"}) == []


def test_reconcile_reports_mismatch():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.reconcile({"a|USD": "9.00", "b|USD": "-10.00"}) == ["a|USD"]


def test_reconcile_compares_numerically_not_textually():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.reconcile({"a|USD": "10", "b|USD": "-10.0"}) == []


def test_reconcile_flags_missing_nonzero_key():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    assert led.reconcile({"a|USD": "10.00"}) == ["b|USD"]


def test_reconcile_ignores_missing_zero_key():
    led = L()
    led.apply("t1", [("a", "USD", "10.00"), ("b", "USD", "-10.00")])
    led.reverse("t1")
    assert led.reconcile({}) == []


def test_reconcile_flags_unknown_nonzero_snapshot_key():
    assert L().reconcile({"ghost|USD": "1.00"}) == ["ghost|USD"]


def test_reconcile_output_is_sorted():
    led = L()
    led.apply("t1", [("z", "USD", "1.00"), ("a", "USD", "-1.00")])
    assert led.reconcile({"z|USD": "0.00", "a|USD": "0.00"}) == ["a|USD", "z|USD"]
