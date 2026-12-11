# Copper form and an eleven-digit UPC

These two fictional SKU rows reproduce two catalog review problems without identifying a distributor. The reference file represents a hypothetical supplier-approved baseline. The staged file classifies a straight tube as coil and drops the leading zero in a separate item's UPC. Read barcode fields as text.

| SKU | Approved | Staged | Release decision |
| --- | --- | --- | --- |
| TUBE-A | Straight hard length | Coil | Hold the form-dependent price lookup and confirm the product form and selling unit. |
| PART-B | 012345678905 | 12345678905 | Hold the identifier join until the supplier confirms the complete value. |

From the repository root:

```sh
python review.py examples/copper-form-and-upc/approved.csv examples/copper-form-and-upc/staged.csv --key sku --field product_form --field upc --fail-on-change
```

Expect two changed SKUs and exit code 1. Comparing the approved file to itself returns zero findings and exits 0. The CLI compares snapshots. An eleven-digit string that appears identically in both files would require a separate length or identifier-validation check.

For the same finding in GitHub Actions, check out this example and run:

```yaml
- name: Compare tube form and UPC
  uses: hunterrosskonopasek-crypto/catalog-change-review@4f50c0ae505ae4a7b48fad3c4773add3ca9d5b42
  with:
    before: examples/copper-form-and-upc/approved.csv
    after: examples/copper-form-and-upc/staged.csv
    compare-columns: |
      product_form
      upc
```

For the price exercise, use illustrative rates of $30.46 and $38.30 per foot. A 20-foot length produces a $156.80 difference between the two lookups. To estimate realized impact, the reviewer needs the governing contract, actual eligible quantities and invoiced unit prices, adjusted for credits and reversals. [Try the margin leakage calculator](https://hunterworkflowconsulting.com/margin-leakage-calculator?from=github).
