from datetime import date
from io import BytesIO
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from research.autolab import binance_quote_inspection as native

DAY=date(2023,9,1)


def rows(times=(1693526400002,1693526400012)):
    header=(','.join(native.HEADER)+'\n').encode()
    return header+b''.join(f'{i+100},100,2,101,3,{t},{t+6}\n'.encode() for i,t in enumerate(times))


class BinanceQuoteInspectionTests(unittest.TestCase):
    def test_native_clocks_do_not_become_receiver_times_or_network_latency(self):
        raw=rows()
        result=native.scan_csv(BytesIO(raw),DAY)
        self.assertEqual(result['counts']['records'],2)
        self.assertEqual(result['publisher_event_minus_transaction_ms']['min'],6)
        self.assertFalse(result['receive_timestamps_present'])
        self.assertFalse(result['quantity_unit_verified'])
        self.assertEqual(result['native_member_sha256'],hashlib.sha256(raw).hexdigest())

    def test_clock_regressions_and_day_boundary_are_reported_without_sorting(self):
        result=native.scan_csv(BytesIO(rows((1693526400002,1693526400001,1693612800000))),DAY)
        self.assertEqual(result['counts']['transaction_time_regressions'],1)
        self.assertEqual(result['counts']['event_time_regressions'],1)
        self.assertEqual(result['counts']['transaction_out_of_declared_day'],1)
        self.assertFalse(result['row_order_changed'])

    def test_trade_schema_and_nonfinite_quote_cannot_pass(self):
        for raw in (b'trade_id,price,quantity\n1,100,1\n',rows().replace(b',100,2,101,3,',b',NaN,2,101,3,')):
            with self.assertRaises(ValueError):
                native.scan_csv(BytesIO(raw),DAY)

    def test_whole_zip_crc_and_exact_member_verified_without_pair_qualification(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)/'original.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('BTCUSDT-bookTicker-2023-09-01.csv',rows())
            result=native.inspect(p,hashlib.sha256(p.read_bytes()).hexdigest(),DAY)
            self.assertTrue(result['zip_crc_checked'])
            self.assertFalse(result['historical_pair_qualified'])
            self.assertEqual(result['strategy_outcomes_computed'],0)
            with self.assertRaisesRegex(ValueError,'checksum differs'):
                native.inspect(p,'0'*64,DAY)

    def test_unexpected_zip_member_never_extracts_or_qualifies(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)/'original.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('../outside.csv',rows())
            with self.assertRaisesRegex(ValueError,'exact bounded native CSV'):
                native.inspect(p,hashlib.sha256(p.read_bytes()).hexdigest(),DAY)


if __name__=='__main__':
    unittest.main()
