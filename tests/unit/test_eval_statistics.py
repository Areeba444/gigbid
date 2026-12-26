import pytest

from evals.common import bootstrap_mean, paired_p_value, wilson


def test_wilson_never_claims_certainty_from_a_perfect_score():
    low, high = wilson(10, 10)
    assert low == pytest.approx(0.722, abs=0.001) and high == pytest.approx(1.0)
    assert wilson(0, 0) == (0.0, 1.0)


def test_paired_test_matches_known_values():
    assert paired_p_value(0, 0) == 1.0
    assert paired_p_value(5, 5) == 1.0
    assert paired_p_value(0, 6) == pytest.approx(0.03125)


def test_bootstrap_is_repeatable_and_contains_the_mean():
    values = [0.0, 1.0, 1.0, 0.0, 1.0]
    low, high = bootstrap_mean(values)
    assert low <= 0.6 <= high
    assert bootstrap_mean(values) == (low, high)
