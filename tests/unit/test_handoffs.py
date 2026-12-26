import pytest
from pydantic import ValidationError

from agent.handoffs import FitReport, HumanDecision, RiskReport


@pytest.mark.parametrize("score", [-0.1, 1.1])
def test_scores_are_bounded(score):
    with pytest.raises(ValidationError):
        RiskReport(score=score, explanation="x")
    with pytest.raises(ValidationError):
        FitReport(score=score, reasons="x")


def test_human_decision_has_no_default_action():
    with pytest.raises(ValidationError):
        HumanDecision()
