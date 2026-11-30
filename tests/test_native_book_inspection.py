from datetime import date
from io import BytesIO
import hashlib
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from research.autolab import native_book_inspection as native

DAY = date(2026, 9, 1)


def record(action='snapshot', ts='1788220800006'):
    return {'instId': 'BTC-USDT-SWAP', 'action': action, 'ts': ts,
            'asks': [['101', '2', '1']], 'bids': [['100', '3', '2']]}


def lines(rows):
    return b''.join((json.dumps(r)+'\n').encode() for r in rows)


def archive(path, data, name='BTC-USDT-SWAP-L2orderbook-400lv-2026-09-01.data'):
    with tarfile.open(path, 'w:gz') as stream:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        stream.addfile(info, BytesIO(data))


class NativeBookInspectionTests(unittest.TestCase):
    def test_complete_native_container_keeps_units_and_receipt_clock_unverified(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)/'original.tar.gz'
            archive(p, lines([record(), record('update', '1788220800016')]))
            checksum = hashlib.sha256(p.read_bytes()).hexdigest()
            row = native.inspect(p, checksum, DAY)
            self.assertEqual(row['inspection']['counts']['records'], 2)
            self.assertEqual(row['inspection']['maximum_successive_event_gap_ms'], 10)
            self.assertTrue(row['gzip_trailer_checked'])
            self.assertFalse(row['inspection']['receive_timestamps_present'])
            self.assertFalse(row['inspection']['native_quantity_unit_verified'])
            self.assertFalse(row['historical_pair_qualified'])
            self.assertEqual(row['strategy_outcomes_computed'], 0)

    def test_delta_operations_are_not_limited_to_snapshot_depth(self):
        update = record('update')
        update['asks'] = [[str(1000+i), '0', '0'] for i in range(435)]
        row = native.scan_lines(BytesIO(lines([record(), update])), DAY)
        self.assertEqual(row['counts']['zero_quantity_updates'], 435)
        self.assertEqual(row['side_level_count_histograms']['update']['435'], 1)
        snapshot = record()
        snapshot['asks'] = update['asks']
        with self.assertRaises(ValueError):
            native.scan_lines(BytesIO(lines([snapshot])), DAY)

    def test_regressions_and_out_of_day_rows_are_counted_without_sort_or_repair(self):
        original = lines([record(), record('update', '1788220800005'), record('update', '1788307200000')])
        row = native.scan_lines(BytesIO(original), DAY)
        self.assertEqual(row['event_timestamp_regressions'], 1)
        self.assertEqual(row['out_of_declared_day_records'], 1)
        self.assertEqual(row['native_member_sha256'], hashlib.sha256(original).hexdigest())

    def test_snapshot_initialization_and_unknown_schema_are_not_guessed(self):
        for value in (record('update'), record() | {'receive_ts': 1788220800006}):
            with self.assertRaises(ValueError):
                native.scan_lines(BytesIO(lines([value])), DAY)

    def test_archive_traversal_and_changed_original_hash_fail(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)/'original.tar.gz'
            archive(p, lines([record()]), '../outside.data')
            with self.assertRaisesRegex(ValueError, 'unexpected native archive member'):
                native.inspect(p, hashlib.sha256(p.read_bytes()).hexdigest(), DAY)
            with self.assertRaisesRegex(ValueError, 'archive hash differs'):
                native.inspect(p, '0'*64, DAY)
            self.assertFalse((Path(directory).parent/'outside.data').exists())

    def test_invalid_numeric_values_and_duplicate_levels_fail(self):
        for level in (['101', 'NaN', '2'], ['-1', '2', '1'], ['101', '2', '.5']):
            row = record()
            row['asks'] = [level]
            with self.assertRaises(ValueError):
                native.scan_lines(BytesIO(lines([row])), DAY)
        row = record()
        row['asks'] *= 2
        with self.assertRaisesRegex(ValueError, 'duplicate price'):
            native.scan_lines(BytesIO(lines([row])), DAY)

    def test_corrupt_gzip_trailer_cannot_be_called_a_complete_inspection(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)/'original.tar.gz'
            archive(p, lines([record()]))
            raw = bytearray(p.read_bytes())
            raw[-8] ^= 1
            p.write_bytes(raw)
            import gzip
            with self.assertRaises((gzip.BadGzipFile, EOFError)):
                native.inspect(p, hashlib.sha256(raw).hexdigest(), DAY)


if __name__ == '__main__':
    unittest.main()
