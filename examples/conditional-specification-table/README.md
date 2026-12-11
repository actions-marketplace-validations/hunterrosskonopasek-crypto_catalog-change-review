# Restore a missing condition in a specification table

A fictional catalog lists two operating modes for a tabletop sorting game. The proposed import describes only the reduced-load mode. Someone reading the result could apply that limit to both modes.

The game's approved source card gives these two entries for `PART-B`.

| Condition on the card | Applicable range |
| --- | --- |
| Blue card, standard load | 2–4 tokens per tray |
| Amber card, reduced load | 1–2 tokens per tray |

The CSVs summarize which entries the storefront displays. The [approved export](approved.csv) says `standard and reduced-load ranges`. The [staged export](staged.csv) says `reduced-load range only`.

## Reproduce the finding

From the repository root, run this command.

```sh
python3 review.py examples/conditional-specification-table/approved.csv examples/conditional-specification-table/staged.csv --field rating_condition --fail-on-change
```

The JSON reports one `changed` finding. Before and after each point to data record 1. The only changed column is `rating_condition`, and the command exits 1. In the GitHub Action, select the same two files with `before` and `after`, and set `compare-columns: rating_condition`.

## Restore the row

1. Find `PART-B` in the source card. Both colors have a range, and each range applies only to its own color.
2. In the proposed specification table, restore the blue-card entry and keep the amber-card entry beside its own range. Preview both rows together. If you have only one range in your authoritative source, hold the change and ask the source owner which conditions apply.
3. Export that corrected table. In this exercise the export summarizes the two rows with `standard and reduced-load ranges`. The [restored CSV](restored.csv) shows the resulting value. Compare it with the approved export.

```sh
python3 review.py examples/conditional-specification-table/approved.csv examples/conditional-specification-table/restored.csv --field rating_condition --fail-on-change
```

The report now has empty `counts` and `findings`, and the command exits 0. This checks that the selected CSV field matches. Read the rendered table against the source card to verify the two ranges and their labels.
