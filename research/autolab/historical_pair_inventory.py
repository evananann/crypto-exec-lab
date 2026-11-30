"""Inspect official common-date candidates, including explicit legacy OKX URL layouts."""
import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from research.autolab.historical_sources import (binance_archive, checksum, download, okx_url,
                                                request, validate_url)
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save
from research.continuous_capture import strict_json


def okx_candidate(raw, day):
    payload = strict_json(raw)
    if payload.get('code') != '0':
        raise ValueError('successful original OKX catalog required')
    stamp = str(int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp()*1000))
    name = f'BTC-USDT-SWAP-L2orderbook-400lv-{day.isoformat()}.tar.gz'
    allowed = {f'https://static.okx.com/cdn/okx/match/orderbook/{part}L2/400lv/daily/{day:%Y%m%d}/'+name:
               'pro_l2' if part else 'legacy_l2' for part in ('pro/', '')}
    found = []
    for group in payload['data']:
        if group['dateAggrType'] != 'daily':
            raise ValueError('wrong native catalog aggregation')
        for detail in group['details']:
            if detail['instType'] != 'SWAP' or detail['instFamily'] != 'BTC-USDT':
                raise ValueError('wrong native catalog instrument')
            for item in detail['groupDetails']:
                validate_url(item['url'])
                if item['filename'] != name or item['dateTs'] != stamp or item['url'] not in allowed:
                    raise ValueError('native date/file/URL layout mismatch')
                found.append({'filename': name, 'url': item['url'], 'venue': 'okx',
                    'instrument': 'BTC-USDT-SWAP', 'catalog_url_layout': allowed[item['url']],
                    'advertised_size_mb': item['sizeMB'], 'message_schema_verified': False})
    if len(found) != 1:
        raise ValueError('exactly one native archive candidate required')
    return found[0]


def acquire(day, out):
    out.mkdir(parents=True, exist_ok=False)
    # Availability-driven candidate only: no returns or source-period substitution.
    meta, raw = request(okx_url(day, 4))
    if raw is None:
        raise ValueError('original OKX catalog unavailable')
    okx = okx_candidate(raw, day)
    (out/'okx-catalog.json').write_bytes(raw)
    leader = binance_archive(day)
    cp, check = request(leader['url']+'.CHECKSUM', limit=8192)
    if check is None:
        raise ValueError('Binance publisher checksum unavailable')
    leader['publisher_sha256'] = checksum(check, leader['filename'])
    (out/'binance.CHECKSUM').write_bytes(check)
    for row in (leader, okx):
        row['access_probe'], _ = request(row['url'], method='HEAD')
        if row['access_probe']['http_status'] != 200:
            raise ValueError('exact original archive not accessible')
    selection = {'day_utc': day.isoformat(), 'observed_at_utc': datetime.now(timezone.utc).isoformat(),
        'selection_basis': 'Separate common-date availability candidate. No policy outcomes or holdout enrollment.',
        'okx_catalog_probe': meta, 'binance_checksum_probe': cp, 'archives': [leader, okx],
        'historical_pair_qualified': False, 'registered_study_eligible': False,
        'implementation_sha256': digest(Path(__file__))}
    save(out/'selection.json', selection)
    results = []
    for row in (leader, okx):
        print('Downloading original', row['venue'], row['filename'], flush=True)
        result = download(row, out)
        save(out/(row['venue']+'-download.json'), result)
        results.append(result)
    save(out/'downloads.json', {'downloads': results, 'historical_pair_qualified': False,
                              'registered_study_eligible': False, 'strategy_outcomes_computed': 0})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--day', type=date.fromisoformat, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    acquire(args.day, args.out)


if __name__ == '__main__':
    main()
