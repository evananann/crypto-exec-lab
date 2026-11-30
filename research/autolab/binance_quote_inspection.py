"""Stream native Binance bookTicker CSV without creating receiver timestamps or fills."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import hashlib
from pathlib import Path
import zipfile

from research.autolab.native_book_inspection import decimal_field
from research.autolab.qualification import digest
from research.autolab.reversal_depth import save

HEADER = ['update_id', 'best_bid_price', 'best_bid_qty', 'best_ask_price', 'best_ask_qty',
          'transaction_time', 'event_time']
MAX_BYTES = 8_000_000_000
MAX_RECORDS = 20_000_000


def integer(value):
    if not value.isascii() or not value.isdigit() or len(value) > 20:
        raise ValueError('bounded unsigned native integer required')
    return int(value)


def scan_csv(stream, day):
    content = hashlib.sha256()
    raw = stream.readline(4097)
    content.update(raw)
    byte_count = len(raw)
    if raw.decode('utf-8-sig').strip().split(',') != HEADER:
        raise ValueError('exact native bookTicker header required; no trade/quote substitution')
    start = int(datetime.combine(day,datetime.min.time(),timezone.utc).timestamp()*1000)
    counts = Counter()
    previous = None
    first = last = None
    max_gap = 0
    min_event_lag = max_event_lag = None
    for index in range(MAX_RECORDS+1):
        raw = stream.readline(4097)
        if not raw:
            break
        if index == MAX_RECORDS or len(raw) > 4096:
            raise ValueError('native CSV row or record budget exceeded')
        byte_count += len(raw)
        if byte_count > MAX_BYTES:
            raise ValueError('native CSV byte budget exceeded')
        content.update(raw)
        fields = raw.decode('ascii').strip().split(',')
        if len(fields) != 7:
            raise ValueError('native bookTicker field count changed')
        update = integer(fields[0])
        bid, bq, ask, aq = (decimal_field(value,positive=i in (0,2)) for i,value in enumerate(fields[1:5]))
        if len(fields[5]) != 13 or len(fields[6]) != 13:
            raise ValueError('native millisecond timestamp fields required')
        transaction, event = integer(fields[5]), integer(fields[6])
        counts['records'] += 1
        counts['crossed_quotes'] += int(bid > ask)
        counts['zero_quantity_quotes'] += int(bq == 0 or aq == 0)
        counts['transaction_out_of_declared_day'] += int(not start <= transaction < start+86_400_000)
        counts['event_out_of_declared_day'] += int(not start <= event < start+86_400_000)
        if previous is not None:
            counts['update_id_regressions'] += int(update < previous[0])
            counts['transaction_time_regressions'] += int(transaction < previous[1])
            counts['event_time_regressions'] += int(event < previous[2])
            counts['equal_event_timestamp_transitions'] += int(event == previous[2])
            max_gap = max(max_gap,event-previous[2])
        lag = event-transaction
        min_event_lag = lag if min_event_lag is None else min(min_event_lag,lag)
        max_event_lag = lag if max_event_lag is None else max(max_event_lag,lag)
        first = event if first is None else first
        last, previous = event, (update,transaction,event)
    if first is None:
        raise ValueError('empty native quote CSV')
    return {'counts':dict(counts),'first_event_ms':first,'last_event_ms':last,
        'observed_event_span_ms':last-first,'maximum_successive_event_gap_ms':max_gap,
        'publisher_event_minus_transaction_ms':{'min':min_event_lag,'max':max_event_lag,
            'meaning':'Difference of two publisher timestamps, not a network/decision latency measurement.'},
        'native_member_bytes':byte_count,'native_member_sha256':content.hexdigest(),
        'receive_timestamps_present':False,'quantity_unit_verified':False,
        'header':HEADER,'row_order_changed':False}


def inspect(path,expected_sha256,day):
    before=digest(path)
    if before!=expected_sha256:
        raise ValueError('original Binance archive checksum differs')
    with zipfile.ZipFile(path) as archive:
        members=archive.infolist()
        name=f'BTCUSDT-bookTicker-{day.isoformat()}.csv'
        if len(members)!=1 or members[0].filename!=name or not 0<members[0].file_size<=MAX_BYTES:
            raise ValueError('exact bounded native CSV member required')
        with archive.open(members[0]) as stream:
            result=scan_csv(stream,day)
        if result['native_member_bytes']!=members[0].file_size:
            raise ValueError('native CSV truncated')
    if digest(path)!=before:
        raise ValueError('original changed during inspection')
    return {'schema_version':1,'status':'NATIVE_STRUCTURE_INSPECTED_NOT_PAIRED_QUALIFIED',
        'archive_filename':path.name,'archive_bytes':path.stat().st_size,'archive_sha256':before,
        'day_utc':day.isoformat(),'inspection':result,'zip_crc_checked':True,
        'historical_pair_qualified':False,'registered_study_eligible':False,
        'strategy_outcomes_computed':0,'implementation_sha256':digest(Path(__file__)),
        'native_numeric_parser_sha256':digest(Path(__file__).with_name('native_book_inspection.py'))}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--day',type=date.fromisoformat,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    result=inspect(args.archive,args.sha256,args.day)
    args.out.mkdir(parents=True,exist_ok=False)
    save(args.out/'inspection.json',result)
    print(result['status'],result['inspection']['counts']['records'])


if __name__=='__main__':
    main()
