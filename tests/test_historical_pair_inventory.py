from datetime import date
import json
import unittest

from research.autolab.historical_pair_inventory import okx_candidate


def catalog(day, prefix=''):
    from datetime import datetime, timezone
    name = f'BTC-USDT-SWAP-L2orderbook-400lv-{day.isoformat()}.tar.gz'
    stamp = str(int(datetime.combine(day,datetime.min.time(),timezone.utc).timestamp()*1000))
    return {'code':'0','data':[{'dateAggrType':'daily','details':[{'instType':'SWAP',
        'instFamily':'BTC-USDT','groupDetails':[{'dateTs':stamp,'filename':name,'sizeMB':'300',
        'url':f'https://static.okx.com/cdn/okx/match/orderbook/{prefix}L2/400lv/daily/{day:%Y%m%d}/'+name}]}]}]}


class HistoricalPairInventoryTests(unittest.TestCase):
    def test_legacy_and_pro_paths_are_explicit_transport_profiles_not_schema_certification(self):
        for prefix, label in (('', 'legacy_l2'), ('pro/', 'pro_l2')):
            day=date(2023,9,1)
            row=okx_candidate(json.dumps(catalog(day,prefix)).encode(),day)
            self.assertEqual(row['catalog_url_layout'],label)
            self.assertFalse(row['message_schema_verified'])

    def test_wrong_date_and_instrument_are_not_silently_replaced(self):
        day=date(2023,9,1)
        with self.assertRaisesRegex(ValueError,'mismatch'):
            okx_candidate(json.dumps(catalog(day)).encode(),date(2023,9,2))
        value=catalog(day)
        value['data'][0]['details'][0]['instFamily']='ETH-USDT'
        with self.assertRaisesRegex(ValueError,'instrument'):
            okx_candidate(json.dumps(value).encode(),day)

    def test_signed_or_unknown_url_layout_cannot_be_used(self):
        day=date(2023,9,1)
        for suffix in ('?Signature=private','/unknown'):
            value=catalog(day)
            value['data'][0]['details'][0]['groupDetails'][0]['url']+=suffix
            with self.assertRaises(ValueError):
                okx_candidate(json.dumps(value).encode(),day)

    def test_multiple_candidates_cannot_be_selected_for_favorable_results(self):
        day=date(2023,9,1)
        value=catalog(day)
        value['data'][0]['details'][0]['groupDetails']*=2
        with self.assertRaisesRegex(ValueError,'exactly one'):
            okx_candidate(json.dumps(value).encode(),day)


if __name__ == '__main__':
    unittest.main()
