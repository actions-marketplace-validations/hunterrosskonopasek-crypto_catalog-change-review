# Can you account for all five supplier rows?

A staging file has three rows and its exception list has two. The supplier sent five. The counts add up even when the import drops an approved pack and includes a pack with no confirmed quantity.

[Try the five fictional quotes and change the order size](https://hunterworkflowconsulting.com/sku-uom-erp-data-pack?utm_source=github&utm_medium=example&utm_campaign=erp_pack_staging#order-units). Two coils of wire can be invoiced as 200 feet or two pieces. Two packs of bows cost $36 and represent 24 bows. The example lets you check the quoted unit before comparing exports.

## Catch the swap

From the repository root, run this with Python 3.8 or later. It uses only the standard library.

```sh
cd examples/erp-pack-staging/handoff
python3 ../../../staging_check.py --unit PC=EA order-units.csv swapped.csv order-exceptions.csv
```

The first check exits 1. Look up the reported records in [the source](order-units.csv), [the changed staging file](swapped.csv) and [the exceptions](order-exceptions.csv). Record 1 is the first data record after the header.

| Source record | Expected disposition | What happened |
| --- | --- | --- |
| 4 · BOW-D | Stage a pack of 12 at $18 | Missing from staging |
| 5 · BOW-E | Hold until the pack count is known | Staging record 3 includes it anyway |

Now compare [the original staging export](order-staging.csv) with the same source and exception list.

```sh
python3 ../../../staging_check.py --unit PC=EA order-units.csv order-staging.csv order-exceptions.csv
```

Three staged rows match. Two rows remain on hold. The check exits 0 because every row is accounted for. **To block an import while any exception remains, add `--require-no-holds`.** That command still exits 1 on this example.

## Use a private export

Run the check on the same machine as the three files. Keep supplier records out of public repositories and issue reports. Use UTF-8 CSV, the exact sample headers, at most 25,000 data records and 8 MiB per file. Include headers even for an empty output. Keep the source in its original order. An exception must name one distinct source record, its exact SKU and a nonblank reason. The check cannot verify the reason or detect a wrong reference between identical SKUs on its own.

The key is the exact SKU and selling unit. Leading zeros matter. A duplicate key needs review, including a duplicate in the hold list. In this example the source code PC means EA. Only use that mapping after verifying it for your file. Each `--unit FROM=TO` maps an exact uppercase code in both source unit columns. It never scales quantities or prices. The remaining fields must match as text, so 2.750 and 2.75 trigger a comparison. No prices, names, SKUs or evidence values appear in the report. It shows counts and up to 50 affected keys with up to five record numbers per file for each.

Exit 1 flags a difference or a requested hold. Exit 2 means the input could not be checked. A clean comparison establishes that the staged rows match the supplied records under those mappings. Verify the underlying quotes, conversion factors, exception decisions and approvals separately.

**Need to create the staging and exception files?** The [SKU and UOM ERP Data Pack](https://hunterworkflowconsulting.com/sku-uom-erp-data-pack?utm_source=github&utm_medium=example&utm_campaign=erp_pack_staging#order-units) includes the offline validator used to produce the two original outputs. The public example and this reconciliation command work without a purchase. To compare two releases after the handoff, [check the approved and proposed files](../README.md).
