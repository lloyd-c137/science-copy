"""Recover original blind decisions without calling a model or changing run files."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

from .run import effective_judges, read_jsonl, validate_judge, workflow_verdict


def paired_results(directory, dataset):
    manifest = json.loads((directory / 'manifest.json').read_text())
    if manifest.get('arm_labels') != {'A':'B Original Seed', 'B':'C Optimized'}:
        raise ValueError('Expected --compare-seed manifest')
    if hashlib.sha256(dataset.read_bytes()).hexdigest() != manifest['dataset_sha256']:
        raise ValueError('Dataset does not match the frozen run')
    cases = {x['case_id']: x for x in read_jsonl(dataset)}
    def log(name):
        return [json.loads(line) for line in (directory / name).read_text().splitlines() if line.strip()]

    sessions = {(s['case_id'], s['replicate'], s['arm']): s
                for s in log('sessions.jsonl')}
    decisions = {(x['case_id'], x['replicate']): x
                 for x in effective_judges(log('judges.jsonl'))}
    for case_id, case in cases.items():
        config = manifest['workflow_cases'][case_id]
        for rep in range(1, manifest['repeats'] + 1):
            row = decisions.get((case_id, rep), {})
            pair = {arm: sessions.get((case_id, rep, arm), {}) for arm in 'AB'}
            available = all(s.get('status') == 'complete' and s['tool_calls'] == 0
                            for s in pair.values())
            judgments = {}
            if available and row.get('judge_output'):
                try:
                    value = json.loads(row['judge_output'])
                    keys = dict(zip(('candidate_x', 'candidate_y'), row['blind_order']))
                    if set(keys.values()) != set(pair):
                        raise ValueError('Invalid pairing')
                    validate_judge(value, case, {k: pair[a]['messages'] for k, a in keys.items()})
                    judgments = {a: value[k] for k, a in keys.items()}
                except (ValueError, KeyError, TypeError) as exc:
                    print(case_id, rep, str(exc), file=sys.stderr)
            for arm, session in pair.items():
                j = judgments.get(arm, {})
                checks = {item['id']:item['status'] for item in j.get('checks', [])}
                required = config['mandatory_check_ids']
                yield {
                    'run':manifest['run_id'], 'case':case_id, 'rep':rep,
                    'split':case['split'], 'group':{'A':'B', 'B':'C'}[arm],
                    'verdict':workflow_verdict(j or None, config) if available else 'BLOCKED',
                    'failed':'+'.join(i for i, status in checks.items() if status == 'fail'),
                    'critical':len(j['critical_failures']) if j else None,
                    'mandatory_pass':sum(checks.get(i) == 'pass' for i in required) if j else None,
                    'required':len(required), 'turns':len(session.get('messages', [])) // 2,
                    'ms':sum(session.get('latencies_ms', [])),
                    'tokens':sum(session['tokens']) if session.get('tokens') else None,
                    'tools':session.get('tool_calls'),
                    **{k:t['score'] for k, t in j.get('dimensions', {}).items()},
                }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pair', nargs=2, type=Path, action='append', required=True,
                        metavar=('RUN_DIR','FROZEN_DATASET'))
    args = parser.parse_args()
    records = [r for dr, path in args.pair for r in paired_results(dr, path)]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(dict.fromkeys(k for r in records for k in r)),
                            lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)
