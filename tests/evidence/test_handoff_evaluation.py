from unittest.mock import Mock

import pytest

from scripts.evaluation import evaluate_handoff as evaluation


@pytest.mark.parametrize("scenario", evaluation.GOLD)
def test_handoff(scenario, monkeypatch):
    client = Mock()
    monkeypatch.setattr(evaluation.monitoring, "_client", client)
    outcome, calls = evaluation.GOLD[scenario]
    assert evaluation.target({"scenario": scenario}) == {"outcome": outcome, "calls": calls}
    client.assert_not_called()


def test_extra_tool_fails_even_if_decision_matches():
    expected = {"outcome": "no_finding", "calls": evaluation.SUPPORT}
    actual = dict(expected, calls=evaluation.FULL)
    assert evaluation.decision(actual, expected)
    assert not evaluation.tool_sequence(actual, expected)


def test_remote_drift_rejected_without_overwriting():
    client = Mock()
    rows = evaluation.examples()
    client.list_examples.return_value = rows[:-1] + [rows[0]]
    with pytest.raises(ValueError):
        evaluation.publish(client, rows)
    client.create_examples.assert_not_called()


def test_publish_new_dataset():
    client = Mock()
    client.has_dataset.return_value = False
    rows = evaluation.examples()
    client.list_examples.return_value = rows
    assert evaluation.publish(client, rows) == rows
    client.create_examples.assert_called_once()
