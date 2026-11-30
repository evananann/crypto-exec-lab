"""Authenticate a required input and reproduce the frozen comparison's ordering veto.

A single invalid required input is sufficient to make the whole comparison
unavailable. No favorable subset, source repair, feature extraction or fit runs.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT/'reports/formal_decision_20261123/original-order-audit.json'
REFERENCE_SHA256 = '05c70ffc83094d2a8344039b2269175b86985efe70f236d7e5c1d0c0b59e009c'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    with path.open('x') as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write('\n')


def reference(plan):
    if sha(REFERENCE) != REFERENCE_SHA256:
        raise ValueError('committed ordering witness changed')
    value = json.loads(REFERENCE.read_bytes())
    original = value['original']
    matches = [s for s in plan['planned_slots'] if s['slot_id'] == original['slot_id']]
    if (len(matches) != 1 or matches[0]['phase'] != original['phase'] or not original['eligible']
            or value['counts']['local_ts_adjacent_regressions'] <= 0):
        raise ValueError('required original witness differs from registered inventory')
    return value


def stream_order(path):
    """Same parsed-event adjacency as frozen Tape, without allocating all events."""
    from cel.ingest.schema import Event
    count = regressions = 0
    previous, previous_line = None, None
    first = None
    content = hashlib.sha256()
    byte_count = 0
    with path.open('rb') as stream:
        for line_number, line in enumerate(stream, 1):
            content.update(line)
            byte_count += len(line)
            if len(line) > 2_000_000:
                raise ValueError('oversized required-input event')
            if not line.strip():
                continue
            event = Event.from_dict(json.loads(line))
            count += 1
            if previous is not None and previous.local_ts > event.local_ts:
                regressions += 1
                if first is None:
                    first = {'previous_line_1based': previous_line, 'current_line_1based': line_number,
                             'previous_local_ts_ms': previous.local_ts, 'current_local_ts_ms': event.local_ts}
            previous, previous_line = event, line_number
    return {'source_sha256': content.hexdigest(), 'source_bytes': byte_count, 'records': count,
            'local_ts_adjacent_regressions': regressions, 'first_regression': first}


def run(out, repository='evananann/crypto-exec-lab', *, now=None):
    # No witness, archive, Event, numerical engine or outcome read before release/source gates.
    from research.empirical_note import current_plan
    from research.model_comparison import verify_lock, write_report
    plan = current_plan(now or datetime.now(timezone.utc))
    if plan is None:
        return None
    lock = verify_lock(plan)
    required = reference(plan)
    expected = required['original']
    out.mkdir(parents=True, exist_ok=False)
    write(out/'started.json', {'scope': 'Required-input availability veto, not a model comparison rerun.',
        'study_id': plan['study_id'], 'slot_id': expected['slot_id'],
        'reference_sha256': REFERENCE_SHA256, 'models_fitted': 0})
    from research.roadmap.released_sources import download_pending
    skipped = {s['slot_id'] for s in plan['planned_slots'] if s['slot_id'] != expected['slot_id']}
    stage = 'authenticate_original'
    try:
        with tempfile.TemporaryDirectory(prefix='required-model-input-') as temporary:
            with closing(download_pending(plan, repository, Path(temporary), completed=skipped)) as originals:
                items = 0
                for source in originals:
                    items += 1
                    if (items != 1 or not source['eligible'] or any(source[k] != expected[k] for k in
                            ('slot_id', 'archive_name', 'archive_sha256', 'source_commit'))):
                        raise ValueError('required original identity or eligibility differs')
                    stage = 'stream_original_order'
                    audit = stream_order(Path(source['tape']))
                    if (audit['source_sha256'] != required['source_sha256'] or audit['source_bytes'] != required['source_bytes']
                            or audit['records'] != required['counts']['records']
                            or audit['local_ts_adjacent_regressions'] != required['counts']['local_ts_adjacent_regressions']):
                        raise ValueError('ordering witness did not reproduce; no availability verdict')
                    if audit['local_ts_adjacent_regressions'] <= 0:
                        raise ValueError('frozen order veto not established')
                    original = {k:source[k] for k in ('slot_id', 'archive_name', 'archive_sha256', 'source_commit', 'eligible')}
                if items != 1:
                    raise ValueError('required original was not restored')
        report = {'status': 'unavailable_data_integrity', 'synthetic': False, 'opportunities': None,
            'common_primary_eligible_opportunities': None, 'folds': [], 'analysis_source_lock': lock,
            'protocol_sha256': sha(ROOT/'research/model_protocol.json'), 'study_id': plan['study_id'],
            'failure': 'receive timestamps regress; do not repair by sorting',
            'scope': 'Authenticated required-input integrity preflight; not a full scientific comparison rerun.',
            'required_original': original, 'ordering_audit': audit, 'reference_sha256': REFERENCE_SHA256,
            'required_originals_replayed': 1, 'other_originals_replayed': 0, 'models_fitted': 0,
            'strategy_outcomes_computed': 0, 'deployment_authorized': False,
            'interpretation': 'UNAVAILABLE: an authenticated required original reproduces the frozen receive-order '
                'veto. That input alone prevents the entire secondary comparison. No inputs were sorted, '
                'repaired or selected for favorable results; no features, labels or models were computed. '
                'Only this required input was replayed. Transport failures remain operational failures, '
                'not scientific unavailability verdicts. Original primary study is unchanged.'}
        write_report(report, out)
        write(out/'required-input-audit.json', audit)
        shutil.copyfile(__file__, out/'model_availability.py')
        manifest = {p.name:sha(p) for p in sorted(out.iterdir()) if p.is_file() and p.name != 'checksums.json'}
        (out/'checksums.json').write_text(json.dumps(manifest, indent=2)+'\n')
        return report
    except Exception as error:
        write(out/'operational-failure.json', {'status': 'OPERATIONAL_FAILURE_NO_AVAILABILITY_VERDICT',
            'stage': stage, 'error_type': type(error).__name__, 'models_fitted': 0,
            'strategy_outcomes_computed': 0, 'action': 'Inspect failed attempt; retain frozen source and input guards.'})
        raise


def artifact_names(repository, run_id):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository) or type(run_id) is not int or run_id <= 0:
        raise ValueError('valid upstream repository/run identity required')
    raw = subprocess.check_output(['gh', 'api',
        f'repos/{repository}/actions/runs/{run_id}/artifacts?per_page=100', '--paginate',
        '--jq', '.artifacts[] | select(.expired == false) | .name'], text=True)
    return raw.splitlines()


def gate(*, now=None, event_name=None, event=None, repository=None):
    from research.empirical_note import current_plan
    from research.model_comparison import verify_lock
    plan = current_plan(now or datetime.now(timezone.utc))
    if plan is None:
        return {'active': False, 'reason': 'PENDING_RELEASE'}
    verify_lock(plan)
    event_name = os.environ.get('GITHUB_EVENT_NAME', '') if event_name is None else event_name
    if event_name == 'workflow_run':
        if event is None:
            event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
        repository = repository or os.environ['GITHUB_REPOSITORY']
        upstream = event['workflow_run']
        if (event['repository']['full_name'] != repository
                or upstream['name'] != 'successor released study report'
                or upstream['head_branch'] != 'main' or upstream['conclusion'] != 'success'):
            raise ValueError('unexpected upstream report identity')
        attempt = upstream['run_attempt']
        if type(attempt) is not int or attempt <= 0:
            raise ValueError('valid original upstream attempt required')
        expected = f"successor-released-report-{upstream['id']}-{attempt}"
        if expected not in artifact_names(repository, upstream['id']):
            return {'active': False, 'reason': 'UPSTREAM_RELEASE_REPORT_NOT_PRODUCED'}
    return {'active': True, 'reason': 'RELEASED_REQUIRED_INPUT_CHECK'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['gate', 'report'], nargs='?', default='report')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--repository', default='evananann/crypto-exec-lab')
    args = parser.parse_args()
    if args.mode == 'gate':
        decision = gate()
        active = str(decision['active']).lower()
        print(f"model_availability_active={active}; reason={decision['reason']}")
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
                stream.write(f'active={active}\n')
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as stream:
                stream.write(f"\nModel availability gate: **{decision['reason']}**. Active: {active}. No new model result is implied.\n")
        return
    if args.out is None:
        parser.error('--out is required for report')
    result = run(args.out, args.repository)
    print('PENDING_RELEASE' if result is None else result['status'])


if __name__ == '__main__':
    main()
