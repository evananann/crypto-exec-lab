from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.autolab import model_availability as availability


def tape(path, times):
    rows = [{'venue': 'binance' if i % 2 == 0 else 'okx', 'kind': 'bbo',
             'local_ts': t, 'exchange_ts': t, 'seq': i+1, 'bid': 100, 'ask': 101,
             'bid_sz': 1, 'ask_sz': 1, 'quantity_unit': 'BTC'} for i,t in enumerate(times)]
    path.write_text('\n'.join(json.dumps(r) for r in rows)+'\n')


class ModelAvailabilityTests(unittest.TestCase):
    def test_gate_precedes_source_archive_and_witness_reads(self):
        with patch('research.empirical_note.current_plan', return_value=None), \
                patch.object(availability, 'reference', side_effect=AssertionError('early witness')), \
                patch('research.model_comparison.verify_lock', side_effect=AssertionError('early lock')):
            self.assertIsNone(availability.run(Path('/tmp/unused-model-availability')))

    def test_changed_source_lock_cannot_produce_unavailable_verdict(self):
        with patch('research.empirical_note.current_plan', return_value={}), \
                patch('research.model_comparison.verify_lock', side_effect=ValueError('source changed')), \
                patch.object(availability, 'reference', side_effect=AssertionError('early witness')):
            with self.assertRaisesRegex(ValueError, 'source changed'):
                availability.run(Path('/tmp/unused-model-availability'))

    def test_stream_matches_frozen_parsed_event_order_without_sorting(self):
        from research.model_engine import Tape
        from cel.ingest.schema import Event
        with TemporaryDirectory() as directory:
            path = Path(directory)/'events.jsonl'
            tape(path, [1000, 999, 1001])
            original = path.read_bytes()
            report = availability.stream_order(path)
            self.assertEqual(report['records'], 3)
            self.assertEqual(report['local_ts_adjacent_regressions'], 1)
            self.assertEqual(report['first_regression']['current_line_1based'], 2)
            self.assertEqual(report['source_sha256'], hashlib.sha256(original).hexdigest())
            self.assertEqual(path.read_bytes(), original)
            with self.assertRaisesRegex(ValueError, 'receive timestamps regress'):
                Tape([Event.from_dict(json.loads(line)) for line in path.read_text().splitlines()],
                     {'leader': 'binance', 'follower': 'okx'})

    def test_malformed_record_is_not_reclassified_as_ordering_verdict(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'events.jsonl'
            path.write_text('{"local_ts": 5}\n')
            with self.assertRaises((ValueError, KeyError, TypeError)):
                availability.stream_order(path)

    def run_fixture(self, root, *, transport_error=False, identity_error=False, clean_order=False):
        path = root/'events.jsonl'
        tape(path, [1000, 1001] if clean_order else [1000, 999])
        audit = availability.stream_order(path)
        original = {'slot_id': '2026-11-13-am', 'archive_name': 'original.tar.gz',
                    'archive_sha256': 'a'*64, 'source_commit': 'b'*40, 'eligible': True}
        reference = {'original': original, 'source_sha256': audit['source_sha256'],
                     'source_bytes': audit['source_bytes'], 'counts': {
                         'records': 2, 'local_ts_adjacent_regressions': 1}}
        plan = {'study_id': 'fixed-study', 'planned_slots': [
            {'slot_id': '2026-11-12-am'}, {'slot_id': original['slot_id']}]}
        source = original | {'tape': str(path)}
        if identity_error:
            source['archive_sha256'] = 'c'*64
        observed = {}
        def originals(given_plan, repository, cache, *, completed):
            observed.update(plan=given_plan, completed=completed)
            if transport_error:
                raise RuntimeError('bounded transport retries exhausted')
            yield source
        with patch('research.empirical_note.current_plan', return_value=plan), \
                patch('research.model_comparison.verify_lock', return_value={'files': {}}), \
                patch.object(availability, 'reference', return_value=reference), \
                patch('research.roadmap.released_sources.download_pending', side_effect=originals), \
                patch('research.model_engine.extract', side_effect=AssertionError('must not extract')), \
                patch('research.model_engine.compare', side_effect=AssertionError('must not compare')):
            report = availability.run(root/'out', now=datetime(2026, 11, 30, tzinfo=timezone.utc))
        self.assertIs(observed['plan'], plan)
        self.assertEqual(observed['completed'], {'2026-11-12-am'})
        return report

    def test_authenticated_counterexample_halts_entire_comparison_without_fits(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            report = self.run_fixture(root)
            self.assertEqual(report['status'], 'unavailable_data_integrity')
            self.assertEqual(report['models_fitted'], 0)
            self.assertEqual(report['strategy_outcomes_computed'], 0)
            self.assertEqual(report['required_originals_replayed'], 1)
            self.assertEqual(report['folds'], [])
            self.assertIsNone(report['opportunities'])
            self.assertFalse((root/'out/operational-failure.json').exists())
            hashes = json.loads((root/'out/checksums.json').read_text())
            for name, expected in hashes.items():
                self.assertEqual(availability.sha(root/'out'/name), expected)

    def test_transport_failure_stays_operational_and_preserves_failure_receipt(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(RuntimeError, 'transport'):
                self.run_fixture(root, transport_error=True)
            failed = json.loads((root/'out/operational-failure.json').read_text())
            self.assertEqual(failed['status'], 'OPERATIONAL_FAILURE_NO_AVAILABILITY_VERDICT')
            self.assertFalse((root/'out/comparison.json').exists())

    def test_changed_original_or_unreproduced_veto_cannot_claim_unavailability(self):
        for option in ('identity_error', 'clean_order'):
            with self.subTest(option=option), TemporaryDirectory() as directory:
                root = Path(directory)
                with self.assertRaises(ValueError):
                    self.run_fixture(root, **{option: True})
                self.assertFalse((root/'out/comparison.json').exists())


class ModelAvailabilityGateTests(unittest.TestCase):
    def event(self):
        return {'repository': {'full_name': 'owner/repo'}, 'workflow_run': {
            'id': 123, 'run_attempt': 2, 'name': 'successor released study report',
            'head_branch': 'main', 'conclusion': 'success'}}

    def test_successful_upstream_without_released_artifact_does_not_start_analysis(self):
        with patch('research.empirical_note.current_plan', return_value={}), \
                patch('research.model_comparison.verify_lock'), \
                patch.object(availability, 'artifact_names', return_value=[]):
            result = availability.gate(event_name='workflow_run', event=self.event(), repository='owner/repo')
        self.assertFalse(result['active'])
        self.assertEqual(result['reason'], 'UPSTREAM_RELEASE_REPORT_NOT_PRODUCED')

    def test_original_attempt_artifact_required_and_explicit_dispatch_still_works(self):
        with patch('research.empirical_note.current_plan', return_value={}), \
                patch('research.model_comparison.verify_lock'), \
                patch.object(availability, 'artifact_names', return_value=['successor-released-report-123-1']) as listing:
            self.assertFalse(availability.gate(event_name='workflow_run', event=self.event(), repository='owner/repo')['active'])
            listing.return_value = ['successor-released-report-123-2']
            self.assertTrue(availability.gate(event_name='workflow_run', event=self.event(), repository='owner/repo')['active'])
            listing.reset_mock()
            self.assertTrue(availability.gate(event_name='workflow_dispatch')['active'])
            listing.assert_not_called()

    def test_artifact_lookup_failure_cannot_be_treated_as_a_noop(self):
        with patch('research.empirical_note.current_plan', return_value={}), \
                patch('research.model_comparison.verify_lock'), \
                patch.object(availability, 'artifact_names', side_effect=RuntimeError('API unavailable')):
            with self.assertRaisesRegex(RuntimeError, 'API unavailable'):
                availability.gate(event_name='workflow_run', event=self.event(), repository='owner/repo')


if __name__ == '__main__':
    unittest.main()
