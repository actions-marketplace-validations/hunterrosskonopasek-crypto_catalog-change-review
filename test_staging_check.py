import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import staging_check as audit

DEMO = Path(__file__).parent / "examples" / "erp-pack-staging" / "handoff"


class StagingCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.paths = [Path(folder.name) / ("private_%s.csv" % i) for i in range(3)]
        self.a = ["00017", "CASE", "EACH", "12", "30.00", "private_ref", "2026-12-01"]
        self.b = ["00017", "EA", "EA", "1", "2.75", "private_each", "2026-12-01"]
        self.c = ["private_sku", "BX", "EA", "", "15.00", "private_count", "2026-12-01"]
        self.source = [self.a, self.b, self.c]
        self.staging = [[self.a[0], "CS", "EA", *self.a[3:]], self.b.copy()]
        self.held = [["3", "private_sku", "private_reason"]]
        self.aliases = ["CASE=CS", "EACH=EA"]

    def write(self):
        for path, cols, records in zip(self.paths, (audit.COLUMNS, audit.COLUMNS, audit.EXCEPTIONS),
                                       (self.source, self.staging, self.held)):
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(cols)
                w.writerows(records)

    def result(self):
        self.write()
        return audit.reconcile(*self.paths, self.aliases)

    def cli(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = audit.main([*map(str, self.paths), "--unit", "CASE=CS", "--unit", "EACH=EA", *extra])
        self.assertNotIn("private_", out.getvalue() + err.getvalue())
        return status, out.getvalue(), err.getvalue()

    def test_fictional_public_example(self):
        def run(name):
            return audit.reconcile(DEMO/"order-units.csv", DEMO/name, DEMO/"order-exceptions.csv", ["PC=EA"])
        first = run("swapped.csv")
        fixed = run("order-staging.csv")
        self.assertEqual(first["counts"], {"missing_staging": 1, "held_in_staging": 1})
        self.assertEqual([x["source_records"] for x in first["examples"]], [[4], [5]])
        self.assertEqual(first["examples"][1]["staging_records"], [3])
        self.assertTrue(fixed["accounted_for"])
        self.assertEqual((fixed["matched_staging_rows"], fixed["held_rows"]), (3, 2))

    def test_same_sku_two_units_reordered(self):
        self.staging.reverse()
        self.assertTrue(self.result()["accounted_for"])
        self.assertFalse(audit.reconcile(*self.paths)["accounted_for"])

    def test_balanced_counts_wrong_handoff(self):
        self.staging[1] = self.c
        self.assertEqual(self.result()["flagged_keys"], 2)
        self.assertEqual(self.cli()[0], 1)

    def test_changed_approval_and_price(self):
        self.staging[1][4:] = ["2.750", "private_ref2", "2026-12-02"]
        self.assertEqual(self.result()["examples"][0]["fields"], list(audit.COLUMNS[4:]))

    def test_multiline_logical_records(self):
        self.a[5] = self.staging[0][5] = "private_a,\nprivate_b"
        self.assertTrue(self.result()["accounted_for"])

    def test_preserve_leading_zeroes(self):
        self.staging[0][0] = "17"
        self.assertEqual(self.result()["counts"], {"missing_staging": 1, "unexpected_staging": 1})

    def test_no_inference_on_duplicate_or_held_keys(self):
        self.source[2] = self.staging[0].copy()
        self.held[0][1] = self.a[0]
        self.assertEqual(self.result()["counts"], {"ambiguous_key": 1})

    def test_duplicate_staging(self):
        self.staging.append(self.staging[1])
        self.assertEqual(self.result()["counts"], {"ambiguous_key": 1})

    def test_bad_hold_pointer(self):
        for text in ("", "0", "1", "03", "4", "-1", "3.0", " 3"):
            with self.subTest(text=text), self.assertRaises(audit.BadExport):
                self.held[0][0] = text
                self.result()

    def test_bad_hold_reason_or_duplicate(self):
        self.held.append(self.held[0])
        with self.assertRaises(audit.BadExport):
            self.result()
        self.held.pop()
        self.held[0][2] = " "
        with self.assertRaises(audit.BadExport):
            self.result()

    def test_bad_map(self):
        for entries in (["PC=EA", "PC=EA"], ["PC=EA", "EA=BX"], ["EA=BX", "PC=EA"], ["PC=PC"], ["EA=ea"]):
            with self.assertRaises(audit.BadExport):
                audit.unit_map(entries)

    def test_empty_data(self):
        self.source, self.staging, self.held = [], [], []
        with self.assertRaises(audit.BadExport):
            self.result()

    def test_all_held(self):
        self.source, self.staging = [self.c], []
        self.held[0][0] = "1"
        self.assertTrue(self.result()["accounted_for"])
        self.assertEqual(self.cli("--require-no-holds")[0], 1)

    def test_malformed(self):
        self.write()
        for data in (b"private_bad_header\n", b"\xff", b"\x00", b""):
            self.paths[0].write_bytes(data)
            self.assertEqual(self.cli()[0], 2)
        self.paths[0].unlink()
        self.assertEqual(self.cli()[0], 2)

    def test_limit(self):
        self.write()
        with patch.object(audit, "SIZE", 10):
            self.assertEqual(self.cli()[0], 2)
        with patch.object(audit, "LIMIT", 2):
            self.assertEqual(self.cli()[0], 2)

    def test_exit_policy_and_privacy(self):
        self.write()
        ok, out, err = self.cli()
        self.assertEqual((ok, err, json.loads(out)["held_rows"]), (0, "", 1))
        self.assertEqual(self.cli("--require-no-holds")[0], 1)
        self.source.pop()
        self.held.clear()
        self.write()
        self.assertEqual(self.cli("--require-no-holds")[0], 0)
