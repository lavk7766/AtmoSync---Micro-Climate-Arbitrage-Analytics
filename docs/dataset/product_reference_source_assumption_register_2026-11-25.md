# Product Reference Source and Assumption Register

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics  
**Review owner:** Lav Kumar, Project Coordinator  
**Review date:** 25 November 2026  
**Status:** Review recorded; canonical approval pending

## File inspected

- `data/reference/product_spoilage_reference_backup.csv`
- The file contains 20 product rows and 12 fields per row.
- The `data_source` field identifies FAO, and the `source_url` field records:
  https://www.fao.org/4/ae075e/ae075e15.htm
- This records the provenance stated in the CSV. It does not independently verify every value against the source.
- The filename identifies this as a backup file; its canonical status is not established by this review.

## Review findings and assumptions

- Treat the listed temperature, humidity, and shelf-life values as reference values for prototype analysis only.
- Do not present them as approved product-specific food-safety limits or operational alert thresholds.
- The 19 November coordinator review flagged Strawberry's 0°C–0°C temperature range and Banana's 2,352–2,352-hour shelf-life range for confirmation.
- Confirm the flagged values, source interpretation, and whether the reference file is the intended canonical version before approval.
- No expert or team approval decision is evidenced in the material reviewed for this entry.

## Handoff and next actions

1. Verify the product values and source details against the cited reference.
2. Resolve the Strawberry and Banana flagged values with the responsible data owner or subject-matter reviewer.
3. Confirm which product reference CSV is canonical.
4. Record the explicit approval decision and any approved prototype assumptions.
5. Hand the reviewed reference and decision record to Aditya for CSV-backed simulator validation.

## Decision

This register records the review and outstanding questions only. It does not approve the CSV, its values, or any production/food-safety threshold.
