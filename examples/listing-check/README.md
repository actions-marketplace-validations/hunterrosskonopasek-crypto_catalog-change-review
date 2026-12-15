# When one part points to two listings

A warehouse clerk scans SKU `00852`. The Shopify row identifies a North Mill NM-205. The eBay listing with that SKU shows NM-206. The listing with the expected part number belongs to the next SKU.

| Shopify data record | eBay record by SKU | eBay record by brand and MPN | Decision |
| --- | --- | --- | --- |
| 1 | 1 | 1 | Both keys agree |
| 2 | 2 | 3 | Check both listings |
| 3 | 3 | 2 | Check both listings |
| 4 | 4 | 4 | Both keys agree |

[Try the four fictional rows in a browser](https://hunterworkflowconsulting.com/shopify-ebay-listing-check?utm_source=github&utm_medium=example&utm_campaign=listing_check). Select **Run the example**, then try the correction. The browser accepts two CSV extracts of up to 5,000 rows and 1 MiB each. For larger catalogs, use the local script below so duplicates in different batches are checked together.

## Reproduce the mismatch

Run these commands from the repository root with Python 3.9 or later and its standard SQLite module. The first writes a new report. Choose a new filename each time.

```sh
python3 listing_check.py examples/listing-check/shopify.csv examples/listing-check/ebay.csv --report review.csv
python3 listing_check.py examples/listing-check/shopify.csv examples/listing-check/corrected.csv --fail-on-hold
```

The first run reports two aligned pairs and two held records on each side. Check the original listing, manufacturer documentation and product condition before deciding which source needs correction. In this example only, the two part numbers on eBay were swapped. The second run finds four aligned pairs. Neither run changes a listing or an export.

## Compare your own files

Prepare two complete UTF-8 comma-separated extracts. Keep identifiers as text so leading zeros survive. Use one line per variant with exactly these columns, in any order.

| File | Required headings |
| --- | --- |
| Shopify | `sku,brand,mpn` |
| eBay | `listing,sku,brand,mpn` |

Use a unique listing or variation reference for each eBay row. If variations share a listing ID, supply a verified variation-level reference. Leave uncertain references unresolved. Never invent a unique ID to get a pass.

Each file can contain up to 500,000 data rows and 256 MiB. Use LF or CRLF endings, at most 4,096 bytes per line including the line ending and 160 UTF-16 code units per field. Standard CSV quoting permits commas and doubled quotes. Embedded line breaks and control characters are rejected. A malformed file stops the comparison.

Work on a trusted local machine with free space for the temporary SQLite database and report. SQLite can write identifiers to the machine’s temporary storage. The script makes no network calls. It prints counts and the optional report contains only file roles, data record numbers starting at 1 after the header, matching record positions where unique and status. A blank position means the script could not show one exact counterpart. Keep both original exports in the same order for review.

## Read the result

- **aligned** means a unique SKU and a unique brand plus manufacturer part number agree exactly on the same pair of records, with a unique eBay reference. Verify product condition, compatibility and variation details separately.
- **crossed** means the two exact keys lead to different records. Review the two positions together.
- **ambiguous** means a key or reference repeats or has a formatting collision. Differences in case, separators or leading zeros can block a match. They never establish one.
- **incomplete** covers missing or suspect values, including common placeholders. **counterpart_held** means the corresponding eBay record has an unresolved reference.
- **conflict** means only part of the identity agrees or the spelling differs. **unmatched** means neither key located a candidate.

Counts describe each file separately. Two held rows on each side can represent a single swap. The CLI groups some hold reasons differently from the browser. A hold always needs review. With `--fail-on-hold`, the command exits 1 when either side has holds. A completed check otherwise exits 0. An input or file error exits 2. Discard any incomplete report.

[Request a scoped catalog review](https://hunterworkflowconsulting.com/shopify-ebay-listing-check?utm_source=github&utm_medium=example&utm_campaign=listing_check#quote) if you need help investigating the holds. Start with the scope and row counts. Keep product files and account credentials out of the inquiry.
