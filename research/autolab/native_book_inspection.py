"""Bounded structural inspection of native OKX history; no BTC conversion or replay."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
from pathlib import Path
import tarfile

from research.autolab.qualification import digest
from research.autolab.reversal_depth import save
from research.continuous_capture import strict_json

MAX_BYTES = 8_000_000_000
MAX_RECORDS = 20_000_000
MAX_LINE = 2_000_000


class BudgetReader:
    def __init__(self, stream):
        self.stream, self.count = stream, 0
    def read(self, size):
        if size < 0 or size > 2_000_000:
            raise ValueError('bounded decompression reads required')
        raw = self.stream.read(size)
        self.count += len(raw)
        if self.count > MAX_BYTES:
            raise ValueError('decompressed byte budget exceeded')
        return raw


def decimal_field(value, *, positive=False):
    if not isinstance(value, str) or len(value) > 128:
        raise ValueError('bounded native decimal string required')
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError('invalid native numeric field') from None
    if not result.is_finite() or result < 0 or positive and result == 0:
        raise ValueError('invalid native price, quantity or order count')
    return result


def scan_lines(stream, day):
    start = int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp()*1000)
    counts, depth = Counter(), {'snapshot': Counter(), 'update': Counter()}
    first = last = previous = None
    previous_raw = None
    max_gap, same_ms, regressions, outside = 0, 0, 0, 0
    content = hashlib.sha256()
    source_bytes = 0
    for index in range(MAX_RECORDS+1):
        raw = stream.readline(MAX_LINE+1)
        if not raw:
            break
        if index == MAX_RECORDS or len(raw) > MAX_LINE:
            raise ValueError('native row or record budget exceeded')
        content.update(raw)
        source_bytes += len(raw)
        row = strict_json(raw)
        if set(row) != {'instId', 'action', 'ts', 'asks', 'bids'} or row['instId'] != 'BTC-USDT-SWAP':
            raise ValueError('native record identity/schema changed; no inferred decoder')
        action = row['action']
        if action not in depth or index == 0 and action != 'snapshot':
            raise ValueError('snapshot must initialize native update stream')
        stamp = row['ts']
        if not isinstance(stamp, str) or not stamp.isascii() or not stamp.isdigit() or len(stamp) != 13:
            raise ValueError('expected native millisecond timestamp string')
        stamp = int(stamp)
        if not start <= stamp < start+86_400_000:
            outside += 1
        for side in ('asks', 'bids'):
            levels = row[side]
            # A depth-400 transition can remove 400 old levels and add 400 new ones.
            limit = 400 if action == 'snapshot' else 800
            if not isinstance(levels, list) or len(levels) > limit or action == 'snapshot' and not levels:
                raise ValueError('invalid native depth list')
            prices = set()
            for level in levels:
                if not isinstance(level, list) or len(level) != 3:
                    raise ValueError('expected native price/quantity/order-count triple')
                price = decimal_field(level[0], positive=True)
                quantity = decimal_field(level[1])
                orders = decimal_field(level[2])
                if orders != orders.to_integral_value() or price in prices or action == 'snapshot' and quantity == 0:
                    raise ValueError('invalid native level or duplicate price within side')
                prices.add(price)
                counts['levels'] += 1
                counts['zero_quantity_updates'] += int(quantity == 0)
            depth[action][len(levels)] += 1
        counts[action] += 1
        counts['records'] += 1
        counts['exact_adjacent_duplicates'] += int(raw == previous_raw)
        if previous is not None:
            regressions += int(stamp < previous)
            same_ms += int(stamp == previous)
            max_gap = max(max_gap, stamp-previous)
        first = stamp if first is None else first
        last, previous, previous_raw = stamp, stamp, raw
    if first is None:
        raise ValueError('empty native history')
    return {'counts': dict(counts), 'first_event_ms': first, 'last_event_ms': last,
        'observed_span_ms': last-first, 'maximum_successive_event_gap_ms': max_gap,
        'equal_timestamp_transitions': same_ms, 'event_timestamp_regressions': regressions,
        'out_of_declared_day_records': outside,
        'native_member_bytes': source_bytes, 'native_member_sha256': content.hexdigest(),
        'side_level_count_histograms': {k:{str(n):v for n,v in sorted(values.items())} for k,values in depth.items()},
        'receive_timestamps_present': False, 'sequence_ids_present': False,
        'native_quantity_unit_verified': False, 'book_reconstructed': False,
        'schema_profile': 'BTC-USDT-SWAP JSON lines: instId/action/ts/asks/bids; three native strings per level.'}


def inspect(path, expected_sha256, day):
    before = digest(path)
    if before != expected_sha256:
        raise ValueError('original archive hash differs')
    expected_name = f'BTC-USDT-SWAP-L2orderbook-400lv-{day.isoformat()}.data'
    result, members = None, 0
    # gzip validates its trailer when drained. No archive member is extracted to disk.
    with gzip.open(path, 'rb') as decoded:
        budget = BudgetReader(decoded)
        with tarfile.open(fileobj=budget, mode='r|') as archive:
            for member in archive:
                members += 1
                if (members != 1 or not member.isfile() or member.name != expected_name
                        or not 0 < member.size <= MAX_BYTES):
                    raise ValueError('unexpected native archive member')
                with archive.extractfile(member) as stream:
                    result = scan_lines(stream, day)
                if result['native_member_bytes'] != member.size:
                    raise ValueError('native member truncated')
        while budget.read(1024*1024):
            pass
    if result is None or digest(path) != before:
        raise ValueError('missing member or original changed during inspection')
    return {'schema_version': 1, 'status': 'NATIVE_STRUCTURE_INSPECTED_NOT_PAIRED_QUALIFIED',
        'archive_filename': path.name, 'archive_bytes': path.stat().st_size, 'archive_sha256': before,
        'day_utc': day.isoformat(), 'inspection': result, 'gzip_trailer_checked': True,
        'decompressed_archive_bytes': budget.count, 'historical_pair_qualified': False,
        'registered_study_eligible': False, 'strategy_outcomes_computed': 0,
        'implementation_sha256': digest(Path(__file__)),
        'limits': 'Native event-time structure only. No BTC conversion, book-state replay, sequence completeness, '
                  'receiver-clock qualification, policy returns or replacement of a missing peer venue.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--day', type=date.fromisoformat, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = inspect(args.archive, args.sha256, args.day)
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out/'inspection.json', result)
    print(result['status'], result['inspection']['counts']['records'])


if __name__ == '__main__':
    main()
