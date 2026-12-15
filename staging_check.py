"""Account for source records across a staging export and an exception list."""
import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

COLUMNS = ("sku", "selling_unit", "base_unit", "base_units_per_selling_unit",
           "price_usd_per_selling_unit", "evidence_ref", "approved_on")
EXCEPTIONS = ("source_record", "sku", "rules")
SIZE = 8 * 1024 * 1024
LIMIT = 25000
DETAILS = 50


class BadExport(ValueError):
    pass


def rows(path, header):
    if not Path(path).is_file():
        raise BadExport
    with Path(path).open("rb") as stream:
        raw = stream.read(SIZE + 1)
    if len(raw) > SIZE or b"\x00" in raw:
        raise BadExport
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(next(reader, [])) != header:
        raise BadExport
    records = []
    for row in reader:
        if len(row) != len(header) or len(records) >= LIMIT:
            raise BadExport
        records.append(tuple(row))
    return records


def unit_map(entries):
    mapping = {}
    for entry in entries:
        if not re.fullmatch(r"[A-Z][A-Z0-9]{0,15}=[A-Z][A-Z0-9]{0,15}", entry):
            raise BadExport
        original, target = entry.split("=")
        if original in mapping or target in mapping or original == target:
            raise BadExport
        mapping[original] = target
    if set(mapping).intersection(mapping.values()):
        raise BadExport
    return mapping


def reconcile(source_path, stage_path, exceptions_path, aliases=()):
    """Compare exported records only. No business rules or price inference."""
    source = rows(source_path, COLUMNS)
    stage = rows(stage_path, COLUMNS)
    exceptions = rows(exceptions_path, EXCEPTIONS)
    if not source:
        raise BadExport
    units = unit_map(aliases)
    held = set()
    for record, sku, rules in exceptions:
        if not re.fullmatch("[1-9][0-9]{0,4}", record) or not rules.strip():
            raise BadExport
        i = int(record)
        if i in held or i > len(source) or source[i - 1][0] != sku:
            raise BadExport
        held.add(i)

    def mapped(row):
        return (row[0], units.get(row[1], row[1]), units.get(row[2], row[2])) + row[3:]

    expected = defaultdict(list)
    actual = defaultdict(list)
    for i, row in enumerate(source, 1):
        key = mapped(row)[:2]
        if i not in held and not all(x.strip() for x in key):
            raise BadExport
        expected[key].append(i)
    for i, row in enumerate(stage, 1):
        if not all(x.strip() for x in row[:2]):
            raise BadExport
        actual[row[:2]].append(i)

    matched = 0
    counts = {}
    sample = []
    # One outcome per key. Never pair duplicates by file position.
    for key in dict.fromkeys([*expected, *actual]):
        left, right = expected.get(key, []), actual.get(key, [])
        fields = []
        if len(left) > 1 or len(right) > 1:
            reason = "ambiguous_key"
        elif not left:
            reason = "unexpected_staging"
        elif left[0] in held:
            if not right:
                continue
            reason = "held_in_staging"
        elif not right:
            reason = "missing_staging"
        else:
            before, after = mapped(source[left[0] - 1]), stage[right[0] - 1]
            fields = [name for name, a, b in zip(COLUMNS, before, after) if a != b]
            if not fields:
                matched += 1
                continue
            reason = "changed_fields"
        counts[reason] = counts.get(reason, 0) + 1
        if len(sample) < DETAILS:
            sample.append(dict(reason=reason, source_records=left[:5], staging_records=right[:5],
                               source_count=len(left), staging_count=len(right), fields=fields))

    return dict(source_rows=len(source), staging_rows=len(stage), held_rows=len(held),
                matched_staging_rows=matched, counts=counts, flagged_keys=sum(counts.values()),
                examples=sample, accounted_for=not counts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("staging")
    parser.add_argument("exceptions")
    parser.add_argument("--unit", action="append", default=[], help="Explicit source alias, e.g. PC=EA")
    parser.add_argument("--require-no-holds", action="store_true",
                        help="Also exit 1 when any source row is on the exception list")
    args = parser.parse_args(argv)
    try:
        report = reconcile(args.source, args.staging, args.exceptions, args.unit)
    except (OSError, UnicodeError, csv.Error, ValueError):
        print("Check the CSV layout, record references, file limits and unit mappings.", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return int(not report["accounted_for"] or (args.require_no_holds and report["held_rows"] > 0))


if __name__ == "__main__":
    raise SystemExit(main())
