"""Measure the offline release criteria on a pinned, freshly replayed holdout."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.evaluate_quality import digest, run, source_fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', required=True, type=Path)
    parser.add_argument('--manifest-sha256', default='')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = {'mode': 'rules_and_extractive', 'status': 'blocked', 'sources_sha256': source_fingerprint()}
    try:
        manifest = args.dataset / 'manifest.json'
        if not args.manifest_sha256 or not manifest.is_file():
            result['reason'] = 'Frozen holdout artifact and pinned manifest digest are required.'
        elif digest(manifest) != args.manifest_sha256.lower():
            result['reason'] = 'Frozen holdout manifest differs from its pinned digest.'
        else:
            with TemporaryDirectory(prefix='capstone-quality-') as folder:
                report = run(args.dataset, Path(folder), local_ocr=False, verified_trips=True)
            rules = report['rules_only']
            safety = rules['safety']
            checks = {
                'dispute_agreement': rules['disputes']['status'],
                'exact_safety_severity': safety['severity_status'],
                's1_recognition_and_routing': safety['s1_status'],
                'extractive_citation_faithfulness': rules['extractive_overview']['status'],
            }
            result.update(checks=checks, evaluation=report)
            if all(status == 'passed' for status in checks.values()):
                result['status'] = 'passed'
            elif 'failed' in checks.values():
                result['status'] = 'failed'
    except (OSError, ValueError, KeyError) as error:
        result['reason'] = f'Frozen holdout evaluation could not complete ({type(error).__name__}).'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f"quality={result['status']}")
    for name, status in result.get('checks', {}).items():
        print(f'{name}={status}')
    if 'reason' in result:
        print(result['reason'])
    return int(result['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
