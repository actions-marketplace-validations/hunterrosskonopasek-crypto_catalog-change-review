"""All inputs are invented. No network, accounts, or buyer data."""
import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import listing_check as lc

BASE = Path(__file__).resolve().parent / 'examples' / 'listing-check'
LEFT = 'sku,brand,mpn\nA,Mill,Part'
RIGHT = 'listing,sku,brand,mpn\nZ,A,Mill,Part'


class ListingCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.a, self.b, self.out = (Path(folder.name) / (k + '.csv') for k in ('source_private', 'listings', 'result'))

    def pair(self, a=LEFT, b=RIGHT, report=None):
        self.a.write_bytes(a.encode())
        self.b.write_bytes(b.encode())
        return lc.compare(self.a, self.b, report)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lc.main(list(map(str, args)))
        return code, out.getvalue(), err.getvalue()

    def test_public_examples(self):
        crossed = lc.compare(BASE/'shopify.csv', BASE/'ebay.csv', self.out)
        self.assertEqual(crossed['aligned_pairs'], 2)
        self.assertEqual(crossed['ebay']['reasons']['crossed'], 2)
        self.assertEqual(crossed['shopify']['held'], 2)
        self.assertEqual(lc.compare(BASE/'shopify.csv', BASE/'corrected.csv')['aligned_pairs'], 4)
        with self.out.open(newline='') as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[2], ['shopify', '2', '2', '3', 'crossed'])
        self.assertEqual(rows[7], ['ebay', '3', '3', '2', 'crossed'])
        self.assertNotIn('00852', self.out.read_text())

    def test_disjoint_batches_have_a_common_key(self):
        n = 5002
        a = ['sku,brand,mpn'] + [f'A{i},Mill,P{i}' for i in range(n)]
        b = ['listing,sku,brand,mpn'] + [f'L{i},A{i},Mill,P{i}' for i in range(n)]
        b[-1] = f'L{n-1},A0,Mill,P{n-1}'
        result = self.pair('\n'.join(a), '\n'.join(b))
        for side in lc.SIDES:
            self.assertEqual(result[side]['held'], 2)
        self.assertEqual(result['aligned_pairs'], 5000)

    def test_leading_zero_padding_and_punctuation_never_authorize(self):
        for value in ('a','A-','A.','A ','Ａ'):
            self.assertEqual(self.pair(b=RIGHT.replace(',A,', ','+value+','))['aligned_pairs'], 0)
        self.assertEqual(self.pair(LEFT.replace('A,','001,'), RIGHT.replace('A,','1,'))['aligned_pairs'], 0)

    def test_duplicate_reference_holds_counterpart(self):
        result = self.pair(LEFT+'\nB,Mill,Other', RIGHT+'\nz,B,Mill,Other')
        self.assertEqual(result['shopify']['reasons'], {'counterpart_held': 2})
        self.assertEqual(result['ebay']['reasons'], {'ambiguous': 2})

    def test_catalog_collision_and_brand_distinction(self):
        self.assertEqual(self.pair(LEFT+'\nB,Mill,Part')['aligned_pairs'], 0)
        self.assertEqual(self.pair(LEFT+'\nB,MILL,P-art')['aligned_pairs'], 0)
        self.assertEqual(self.pair(LEFT+'\nB,Second,Part')['aligned_pairs'], 1)

    def test_placeholders_and_error_values(self):
        for value in ('NONE','', 'N/A','tbd','Unbranded','1E+05','#REF!','#N/A','Does not apply','Not specified','(N/A)',r'N\A','No Part Number',
                      'Not supplied','Unknown MPN',' =A','???'):
            self.assertEqual(self.pair(LEFT.replace('Part',value),RIGHT.replace('Part',value))['aligned_pairs'],0)
        self.assertEqual(self.pair(b=RIGHT.replace('Z,','N/A,'))['aligned_pairs'],0)

    def test_invisible_and_corrupt_rejected(self):
        for ch in ('\0','\u200b','\u2065','\ue000','\ufe0f','\ufffd','\u034f','\u202e','\U000e0101','\t','\x7f'):
            with self.assertRaises(lc.InputError):
                self.pair(b=RIGHT.replace('Z,','Z'+ch+','))

    def test_unmatched_and_conflicting_are_separate(self):
        self.assertEqual(self.pair(b=RIGHT.replace('Part','Other'))['ebay']['reasons'], {'conflict':1})
        self.assertEqual(self.pair(b=RIGHT.replace('A,Mill','B,Other'))['shopify']['reasons'], {'unmatched':1})

    def test_utf8_bom_quotes_nonascii_and_reordered_headers(self):
        data = self.pair('\ufeffBRAND,mpn,sku\r\n"Müller, Nord","x""y",001\r\n',
                         'listing,sku,brand,mpn\n111,001,"Müller, Nord","x""y"')
        self.assertEqual(data['aligned_pairs'],1)

    def test_malformed_input_cannot_create_report(self):
        for raw in ('','sku,brand,mpn','sku,sku,mpn\na,b,c','sku,brand,mpn\na,b',
                    LEFT+'"',LEFT+'\n\n',LEFT+',x','sku,brand,mpn\n"a"x,b,c',LEFT+'x'*161,LEFT+'\r\r\n'):
            with self.assertRaises(lc.InputError):
                self.pair(raw,report=self.out)
            self.assertFalse(self.out.exists())

    def test_limits(self):
        for name, value in [('MAX_BYTES',5), ('MAX_LINE',7), ('MAX_ROWS',1)]:
            with patch.object(lc,name,value):
                with self.assertRaises(lc.InputError):
                    self.pair(LEFT+'\nB,Mill,More')

    def test_bad_utf8_and_no_file_path_in_messages(self):
        self.a.write_bytes(b'sku,brand,mpn\nprivate,\xfe,abc')
        code, out, err = self.cli(self.a,self.b)
        self.assertEqual((code,out),(2,''))
        self.assertNotIn('private',err)
        self.assertNotIn(str(self.a),err)

    def test_never_overwrite_a_source_or_an_existing_report(self):
        self.pair()
        self.out.write_text('prior')
        for path in (self.a, self.b, self.out):
            before=path.read_bytes()
            self.assertEqual(self.cli(self.a,self.b,'--report',path)[0],2)
            self.assertEqual(path.read_bytes(),before)

    def test_cli_codes_and_no_identifiers(self):
        self.pair(b=RIGHT.replace('Part','Secret'))
        args=(self.a,self.b,'--report',self.out,'--fail-on-hold')
        code,out,err=self.cli(*args)
        self.assertEqual(code,1)
        self.assertEqual(json.loads(out)['aligned_pairs'],0)
        for s in ['Secret', 'Mill', 'Part', 'source_private']:
            self.assertNotIn(s,out+err+self.out.read_text())
        self.assertEqual(self.cli(self.a,self.b)[0],0)
        self.pair()
        self.assertEqual(self.cli(self.a,self.b,'--fail-on-hold')[0],0)


if __name__ == '__main__':
    unittest.main()
