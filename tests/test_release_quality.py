"""Check that release quality evidence can neither be missing nor invented."""

import json
import sys

import pytest

from ci import quality
from scripts.evaluate_quality import score_policy


def test_quality_blocks_a_missing_or_changed_manifest(tmp_path, monkeypatch):
    output = tmp_path / 'quality.json'
    monkeypatch.setattr(sys, 'argv', ['quality', '--dataset', str(tmp_path), '--output', str(output),
                                    '--manifest-sha256', '0' * 64])
    for manifest_exists in (False, True):
        if manifest_exists:
            (tmp_path / 'manifest.json').write_text('{}', encoding='utf-8')
        assert quality.main() == 1
        assert json.loads(output.read_text())['status'] == 'blocked'


@pytest.mark.parametrize(('incorrect', 'status'), [(0, 'passed'), (3, 'failed')])
def test_extractive_quality_checks_source_claims(incorrect, status):
    source = {'policy': {'1': 'Verified provision.'}}
    results = [({'citation': 'policy', 'claims': {'1': 'Invented provision.' if index < incorrect
                                                  else 'Verified provision.'}, 'missing_evidence': False},
                {'policy_id': 'policy', 'answerable': True}) for index in range(50)]
    results.extend([({'citation': None, 'claims': {}, 'missing_evidence': True},
                     {'policy_id': None, 'answerable': False})] * 20)
    score = score_policy(results, source)
    assert score['status'] == status
    assert score['supported'] == 50 - incorrect
