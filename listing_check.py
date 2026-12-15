"""Compare complete Shopify and eBay extracts locally. No marketplace calls or writes."""
import argparse
from collections import Counter
from contextlib import closing, nullcontext
import csv
import json
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata

MAX_ROWS = 500_000
MAX_BYTES = 256 * 1024 * 1024
MAX_LINE = 4096
SIDES = ("shopify", "ebay")
UNKNOWN = frozenset("""
NA NONE NIL NULL UNKNOWN DOESNOTAPPLY NOTAPPLICABLE NOTAVAILABLE NOTPROVIDED UNDEFINED
NOTSPECIFIED NOTSUPPLIED NOPARTNUMBER UNKNOWNMPN UNKNOWNPARTNUMBER NOPART NOTKNOWN NOINFO NOINFORMATION NOTLISTED NOTASSIGNED NOTGIVEN UNSPECIFIED NOTDEFINED NOTAPPLICABLE NAAVAILABLE UNAVAILABLE NOTDISCLOSED
NAN TBD PENDING NOTSET MISSING NOMPN UNBRANDED GENERIC
""".split())
BAD = re.compile(r"[\x00-\x1f\x7f-\x9f\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f"
                 r"\u2028\u2029\u3164\ufe00-\ufe0f\uffa0\ufff0-\ufff8\ufffd\U000e0000-\U000e0fff]")
FIELD = r'(?:"(?:[^"]|"")*"|[^,"]*)'
ROW = re.compile(FIELD + r'(?:,' + FIELD + r'){2,3}')
SCIENTIFIC = re.compile(r'[+-]?[0-9]+(?:[.,][0-9]*)?[eE][+-]?[0-9]+')
REMOVE = re.compile(r'[\s./_-]+')
ZERO = re.compile(r'(?<![0-9])0+(?=[0-9])')


class InputError(Exception):
    """Messages contain only fixed text, side and record positions."""


def identity(value):
    if (len(value) > 160 or BAD.search(value)
            or (not value.isascii() and (len(value.encode('utf-16-le')) > 320 or
                                         any(unicodedata.category(c) in ('Cf', 'Cn', 'Co') for c in value)))):
        raise InputError('long or unreadable field')
    canonical = unicodedata.normalize('NFKC', value)
    key = ZERO.sub('', REMOVE.sub('', canonical.upper()))
    useful = (canonical.strip() == canonical and canonical[:1] not in '=+@#'
              and any(c.isalnum() for c in canonical) and re.sub('[^A-Z0-9]', '', key) not in UNKNOWN
              and not SCIENTIFIC.fullmatch(canonical))
    return (value if useful else None), (key or None)


def fields(line):
    text = line[:-2] if line.endswith('\r\n') else line.removesuffix('\n')
    if '\r' in text or not ROW.fullmatch(text):
        raise InputError('bad quoting, empty record or column count')
    return next(csv.reader([text], strict=True))


def read_export(path, side):
    names = ('sku', 'brand', 'mpn') + (('listing',) if side else ())
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise InputError('not a regular file of the supported size')
    used = 0
    record = 0
    try:
        with path.open('rb') as f:
            while True:
                raw = f.readline(MAX_LINE + 1)
                if not raw:
                    break
                used += len(raw)
                if len(raw) > MAX_LINE or used > MAX_BYTES or record > MAX_ROWS:
                    raise InputError('file, record or row limit exceeded')
                row = fields(raw.decode('utf-8' if record else 'utf-8-sig'))
                if len(row) != len(names):
                    raise InputError('column count differs')
                if not record:
                    header = [x.strip().lower() for x in row]
                    if set(header) != set(names):
                        raise InputError('unexpected headings')
                    perm = [header.index(k) for k in names]
                else:
                    sku, brand, part, *listing = (identity(row[i]) for i in perm)
                    ref, normalized_ref = listing[0] if side else (True, None)
                    # U+0000 is forbidden at input, so the two components cannot overlap.
                    mpn = brand[0] + '\0' + part[0] if brand[0] and part[0] else None
                    loose = brand[1] + '\0' + part[1] if brand[1] and part[1] else None
                    yield (side, record, sku[0], mpn, sku[1], loose, normalized_ref, bool(ref))
                record += 1
        if record < 2:
            raise InputError('include headings and at least one data record')
    except (UnicodeError, csv.Error, InputError) as exc:
        reason = str(exc) if isinstance(exc, InputError) else 'invalid UTF-8 or CSV'
        raise InputError(f'{SIDES[side]} record {record} (0 is the header): {reason}') from None


# Store the entire key space in a temporary, disk-backed database. A zero position
# means that two or more rows share the search key. Never select the first such row.
SCHEMA = """
PRAGMA cache_size=-16384;
PRAGMA temp_store=FILE;
CREATE TABLE item(side INTEGER,n INTEGER,sku TEXT,part TEXT,s TEXT,p TEXT,ref TEXT,valid INTEGER,
                  PRIMARY KEY(side,n)) WITHOUT ROWID;
CREATE TABLE lookup(side INTEGER,kind INTEGER,k TEXT,n INTEGER,PRIMARY KEY(side,kind,k)) WITHOUT ROWID;
"""
QUERY = """
SELECT a.side, a.n,
 CASE WHEN a.sku=b.sku THEN b.n END, CASE WHEN a.part=c.part THEN c.n END,
 CASE
  WHEN a.sku IS NULL OR a.part IS NULL OR a.valid=0 THEN 'incomplete'
  WHEN x.n=0 OR y.n=0 OR u.n=0 OR v.n=0 OR own_ref.n=0 THEN 'ambiguous'
  WHEN b.n IS NULL AND c.n IS NULL THEN 'unmatched'
  WHEN a.sku=b.sku AND a.part=c.part AND b.n<>c.n THEN 'crossed'
  WHEN b.n IS NULL OR c.n IS NULL OR a.sku IS NOT b.sku OR a.part IS NOT c.part THEN 'conflict'
  WHEN b.valid=0 OR other_ref.n=0 THEN 'counterpart_held'
  ELSE 'aligned' END
FROM item a
LEFT JOIN lookup x ON x.side=a.side AND x.kind=0 AND x.k=a.s
LEFT JOIN lookup y ON y.side=a.side AND y.kind=1 AND y.k=a.p
LEFT JOIN lookup u ON u.side=1-a.side AND u.kind=0 AND u.k=a.s
LEFT JOIN lookup v ON v.side=1-a.side AND v.kind=1 AND v.k=a.p
LEFT JOIN item b ON b.side=u.side AND b.n=u.n
LEFT JOIN item c ON c.side=v.side AND c.n=v.n
LEFT JOIN lookup own_ref ON own_ref.side=1 AND own_ref.kind=2 AND own_ref.k=a.ref
LEFT JOIN lookup other_ref ON other_ref.side=1 AND other_ref.kind=2 AND other_ref.k=b.ref
ORDER BY a.side, a.n
"""


def compare(shopify, ebay, report=None):
    totals = [Counter(), Counter()]
    with closing(sqlite3.connect('')) as db:
        db.executescript(SCHEMA)
        for side, path in enumerate((shopify, ebay)):
            db.executemany('INSERT INTO item VALUES (?,?,?,?,?,?,?,?)', read_export(path, side))
        for kind, column in enumerate(('s', 'p', 'ref')):
            db.execute(f"""INSERT INTO lookup SELECT side, ?, {column}, n FROM item
                           WHERE {column} IS NOT NULL
                           ON CONFLICT(side,kind,k) DO UPDATE SET n=0""", (kind,))
        # Both sources have been validated before a report file can be created.
        with (report.open('x', encoding='utf-8', newline='') if report else nullcontext()) as out:
            if out:
                writer = csv.writer(out)
                writer.writerow(('file', 'record', 'other_sku_record', 'other_brand_mpn_record', 'status'))
            for side, n, sku, part, code in db.execute(QUERY):
                totals[side][code] += 1
                if out:
                    writer.writerow((SIDES[side], n, sku, part, code))
    pairs = totals[0]['aligned']
    if pairs != totals[1]['aligned']:
        raise InputError('reciprocal count mismatch')
    result = {'aligned_pairs': pairs}
    for side, counts in zip(SIDES, totals):
        size = sum(counts.values())
        result[side] = {'records': size, 'held': size - pairs, 'reasons': dict(counts)}
    return result


def main(argv=None):
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('shopify', type=Path)
    arg.add_argument('ebay', type=Path)
    arg.add_argument('--report', type=Path, help='write a new, position-only review CSV')
    arg.add_argument('--fail-on-hold', action='store_true')
    opt = arg.parse_args(argv)
    try:
        result = compare(opt.shopify, opt.ebay, opt.report)
    except (InputError, OSError, sqlite3.Error) as exc:
        reason = str(exc) if isinstance(exc, InputError) else 'check files, free disk space and new report path'
        print('No comparison. Discard any partial report. ' + reason, file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return int(opt.fail_on_hold and any(result[side]['held'] for side in SIDES))


if __name__ == '__main__':
    sys.exit(main())
