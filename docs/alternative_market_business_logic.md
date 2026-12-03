# AtmoSync — Alternative Market and Transport Cost Model

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics
**Prepared by:** Lav Kumar
**Role:** Project Coordinator, Documentation & Integration Manager
**Task:** Day 20 — Alternative Market and Transport Cost Model
**Date:** 29 November 2026
**Status:** Business-logic review and assumptions document; team approval pending

---

## 1. Objective

The objective of the alternative-market model is to evaluate whether a shipment at risk of spoilage could obtain a better commercial outcome by being redirected to an alternative market rather than continuing to its original destination.

The model should combine:

- Product and shipment information.
- Current-market price.
- Verified alternative-market offer.
- Product condition and remaining usable shelf life.
- Route distance and estimated travel time.
- Additional transport and handling costs.
- Price, route and data-source reliability.

The model is intended to support human decision-making. It must not automatically recommend rerouting based only on a higher commodity benchmark price.

**Current implementation status:** This document defines the proposed business logic. It does not establish that a complete alternative-market calculation or operational rerouting system has been implemented.

---

## 2. Business Problem

Temperature, humidity and vibration conditions can affect the quality and remaining usable life of products during transportation.

When a shipment experiences an environmental excursion, continuing to the original destination may not always be the best commercial option. An alternative destination may be worth evaluating if:

1. The product remains suitable for sale under the applicable quality requirements.
2. A buyer or market has a verifiable offer for the product.
3. The alternative destination can be reached within the product's remaining usable time.
4. The expected additional revenue is greater than the incremental costs and risks of changing the destination.
5. The alternative route and operational arrangements are feasible.

A higher advertised or benchmark price does not by itself prove that rerouting is beneficial.

---

## 3. Proposed Business Logic

The model should evaluate the shipment in the following sequence.

### Step 1 — Identify the shipment

Retrieve or verify:

- Container ID.
- Shipment or batch ID, if available.
- Product name and variety or grade.
- Quantity and quantity unit.
- Current origin and destination.
- Current shipment status.
- Product quality or condition information.

A telemetry record should not be treated as sufficient shipment information unless it can be reliably associated with the relevant container and product metadata.

### Step 2 — Assess product condition

Use available sensor telemetry and approved product-reference information to assess whether the shipment has experienced relevant environmental excursions.

Potential inputs include:

- Temperature readings.
- Humidity readings.
- Vibration readings, where relevant.
- Event timestamps.
- Excursion duration and severity, when supported by approved definitions.
- Estimated remaining usable shelf life, if a validated method is available.

Product reference values currently recorded in the project are provisional. They must not be presented as approved food-safety limits or operational thresholds without confirmation.

The model must not infer remaining shelf life from a single temperature reading or an unvalidated formula.

### Step 3 — Establish the current-market baseline

Record the best available current-destination commercial value.

Preferred input:

- A verified current-market buyer offer for the same product, grade, quantity basis, currency and relevant time period.

If a verified local offer is unavailable, a benchmark price may be displayed as contextual reference information. It must be labelled as a benchmark and must not silently replace an actual market offer.

### Step 4 — Evaluate alternative destinations

For each candidate destination, obtain:

- A verified local buyer or market offer.
- Product and quality compatibility.
- Offer date and validity period.
- Quantity the buyer is willing to accept.
- Currency and price unit.
- Route and transport mode.
- Estimated travel time.
- Incremental transport and handling costs.
- Operational feasibility and delivery constraints.

A candidate destination with no verifiable offer should be marked as insufficient commercial evidence rather than treated as a confirmed opportunity.

### Step 5 — Calculate the estimated financial difference

Compare the estimated value at the alternative destination with the baseline value at the current destination.

Subtract additional costs caused by changing the destination.

The calculation must use consistent product quantities, units, currencies and price bases.

### Step 6 — Apply operational feasibility checks

Before presenting a candidate as viable, check:

- Whether the product can reach the destination within its remaining usable time.
- Whether the route is supported by sufficiently reliable information.
- Whether the buyer offer is still valid.
- Whether the buyer can accept the shipment quantity and quality.
- Whether the transport provider can execute the change.
- Whether additional handling, storage or regulatory requirements apply.

### Step 7 — Present the result

The output should distinguish:

- Potentially favourable alternative.
- No estimated financial improvement.
- Operationally infeasible alternative.
- Insufficient or stale input data.
- Requires human verification.

The result is decision support, not an automatic rerouting instruction.

---

## 4. Global Commodity Benchmark Prices: Meaning and Limitations

### 4.1 Existing project source

The project dataset inventory identifies:

`data/raw/commodity_prices/CMO-Historical-Data-Monthly.xlsx`

The workbook describes its source as World Bank Commodity Price Data (The Pink Sheet).

The inspected workbook structure includes:

- Monthly Prices.
- Monthly Indices.
- Description.
- Index Weights.
- Mismatch Details.

The Monthly Prices sheet contains monthly nominal prices in US dollars. Commodity measurement units vary, for example dollars per barrel, kilogram, metric tonne and troy ounce.

The Monthly Indices sheet contains commodity-group indices with a base year of 2010 = 100.

The workbook displays an update date of 3 November 2026 in the project inventory.

### 4.2 Why a global benchmark is not a local market offer

A global benchmark is a reference indicator. It does not establish the price that a particular buyer will pay for a particular shipment in a particular destination market.

A benchmark may differ from an actual local offer because of:

1. **Geographical differences:** Local prices may reflect regional supply, demand, availability and market conditions.
2. **Product differences:** Variety, grade, size, maturity, quality and packaging can affect the price.
3. **Quantity differences:** A quoted price may apply to a different transaction size.
4. **Time differences:** A monthly historical value may not represent the price available when the shipment arrives.
5. **Commercial terms:** Wholesale, retail, farm-gate, export and delivered prices are not interchangeable.
6. **Currency and unit differences:** The benchmark may use USD and a different measurement unit from the local transaction.
7. **Transaction costs:** Taxes, commissions, market fees, loading, unloading, storage and other costs may not be included.
8. **Market access:** A benchmark does not prove that a buyer exists or is willing to purchase the shipment.

### 4.3 Required labelling

The application should identify price information using explicit source classifications, such as:

| Price classification | Meaning | Permitted interpretation |
|---|---|---|
| Global benchmark | Published commodity reference price | Contextual comparison only |
| Historical market price | Recorded price from a specified market and date | Historical reference |
| Local market observation | Observed price from a named local market and date | Market context, subject to source quality |
| Verified buyer offer | Offer from an identifiable buyer with quantity, quality and validity details | Candidate commercial input |
| Estimated price | Modelled or inferred value | Estimate; not a confirmed offer |

A global benchmark must never be displayed as a verified local buyer offer.

### 4.4 Recommended price provenance fields

For each price record, capture where available:

- Product name and variety or grade.
- Market or geographical location.
- Price value.
- Currency.
- Price unit.
- Quantity basis.
- Price type.
- Source name.
- Source URL or reference.
- Observation or publication date.
- Offer validity period, where applicable.
- Quality or delivery conditions.
- Data retrieval timestamp.

The current World Bank workbook provides benchmark context, but it does not by itself provide all the information needed for a verified local buyer offer.

---

## 5. Required Inputs for Alternative-Market Comparison

The following inputs are required before a reliable comparison can be made.

| Input | Description | Why it is required |
|---|---|---|
| Container ID | Shipment/container identifier | Connects telemetry and shipment records |
| Shipment or batch ID | Identifier for the specific consignment, if available | Distinguishes separate shipments |
| Product | Product name, variety and grade | Ensures comparable prices |
| Quantity | Shipment quantity | Calculates shipment value |
| Quantity unit | kg, tonne, box or another agreed unit | Prevents unit mismatch |
| Product condition | Quality and condition assessment | Determines market acceptability |
| Current-market price | Price basis at the original destination | Establishes baseline value |
| Alternative-market price | Verified offer at the candidate destination | Estimates alternative value |
| Price currency | Currency of each price | Enables consistent comparison |
| Price unit | For example, currency per kg or per tonne | Enables comparable calculations |
| Price timestamp | Observation date and time | Helps assess freshness |
| Offer validity | Period during which the offer is valid | Avoids using expired offers |
| Origin and destination | Shipment and candidate market locations | Defines the comparison |
| Route distance | Distance for each relevant route | Supports logistics assessment |
| Estimated travel time | Expected time to destination | Checks delivery feasibility |
| Transport cost | Cost for the relevant route and shipment | Calculates incremental cost |
| Handling and storage cost | Additional destination-related costs | Prevents overstating the benefit |
| Currency conversion rate | Rate and timestamp, if currencies differ | Normalizes financial values |
| Remaining usable time | Validated estimate, if available | Checks product delivery feasibility |

If a required input is missing, the model should flag the comparison as incomplete rather than silently substituting an unrelated value.

---

## 6. Proposed Calculation

### 6.1 Normalize prices

Before comparing prices, convert them to a common basis:

- Same currency.
- Same quantity unit.
- Same product or grade.
- Same commercial basis, where possible.
- Comparable observation or offer dates.

For example, a price quoted per metric tonne must be converted before comparing it with a price quoted per kilogram.

If currency conversion is required, record the exchange-rate source and timestamp.

### 6.2 Baseline value

For a shipment with a comparable current-market price:

`Current-market gross value = Saleable quantity × Current-market unit price`

### 6.3 Alternative-market value

`Alternative-market gross value = Saleable quantity × Alternative-market unit price`

The saleable quantity should reflect any validated quantity loss or buyer acceptance limit. Do not assume that the full original shipment quantity can be sold.

### 6.4 Incremental costs

`Incremental cost = Alternative-route cost − Baseline-route cost + Additional handling and other incremental costs`

Only include costs that are defined and supported by data.

The model should avoid double-counting costs that are already included in a delivered buyer offer or existing transport contract.

### 6.5 Estimated net difference

`Estimated net difference = Alternative-market gross value − Current-market gross value − Incremental cost`

Interpretation:

- Positive: The alternative has a higher estimated value after the included incremental costs.
- Zero: No estimated financial difference under the included assumptions.
- Negative: The alternative has a lower estimated value under the included assumptions.

This is an **estimated net difference**, not necessarily profit. It is not a complete profit calculation unless all relevant revenue adjustments and costs are included.

### 6.6 Illustrative example

The following figures are hypothetical and are provided only to explain the calculation. They are not actual AtmoSync market offers or transport quotations.

Assumptions:

- Saleable quantity: 1,000 kg.
- Current-market offer: ₹40/kg.
- Alternative-market offer: ₹45/kg.
- Baseline transport cost: ₹5,000.
- Alternative-route transport cost: ₹8,000.
- Additional handling cost: ₹500.

Calculation:

| Item | Amount |
|---|---:|
| Current-market gross value | ₹40,000 |
| Alternative-market gross value | ₹45,000 |
| Difference in gross value | +₹5,000 |
| Incremental transport cost | ₹3,000 |
| Additional handling cost | ₹500 |
| Estimated net difference | **+₹1,500** |

Under these assumptions, the alternative destination has an estimated advantage of ₹1,500 before any other costs or adjustments not included in the example.

This result does not prove that rerouting is feasible. The offer must be verified, and travel time, remaining product usability, buyer acceptance and operational constraints must also be checked.

---

## 7. Why Transport Cost and Travel Time Are Both Required

### 7.1 Transport cost

A destination with a higher price may still produce a worse financial outcome if reaching it requires substantially more expenditure.

Transport-cost inputs may include:

- Additional vehicle or carrier charges.
- Fuel or distance-based charges.
- Toll and route fees.
- Mode-change charges.
- Loading and unloading.
- Cold storage or refrigeration.
- Handling and transfer fees.
- Other documented incremental costs.

The model needs a consistent cost basis. It must distinguish total route cost from incremental cost relative to the original plan.

### 7.2 Travel time

A financially attractive destination may be operationally unsuitable if the product cannot reach it in time.

Travel-time assessment should consider:

- Estimated route duration.
- Current shipment location.
- Remaining journey.
- Transfer and handling time.
- Waiting or market receiving time.
- Buyer delivery window.
- Product's validated remaining usable time.

A route's estimated travel duration is not a guarantee of actual delivery time.

### 7.3 Route evidence classification

The current project route review records:

| Container | Route evidence | Model treatment |
|---|---|---|
| CONT001 | Delhi–Agra–Lucknow road route; OpenStreetMap/OSRM geometry recorded | Sourced route geometry; travel and cost assumptions still require validation |
| CONT002 | Illustrative waypoints | Do not treat as a verified operational route |
| CONT003 | Illustrative waypoints | Do not treat as a verified operational route |
| CONT004 | Illustrative waypoints | Do not treat as a verified operational route |
| CONT005 | Illustrative waypoints | Do not treat as a verified operational route |

The CONT001 route file records a distance of 533.88 km and an estimated duration of 6.62 hours. These are route estimates, not verified transport quotations or guaranteed delivery times.

The project currently records simulated GPS positions. Simulated coordinates must not be represented as independently observed real-world tracking data.

---

## 8. Data Integration Dependencies

The current project documentation identifies the following dependencies.

### 8.1 Container metadata

The proposed container metadata structure includes:

- CONTAINER_ID.
- PRODUCT_NAME.
- QUANTITY.
- QUANTITY_UNIT.
- ORIGIN.
- DESTINATION.
- BATCH_ID.
- SOURCE_TYPE.

The schema remains subject to team review.

A recent team integration update reported that 109 of 113 telemetry records had no matching container metadata. Until the relationship is resolved, the model cannot assume that every telemetry record can be associated with a known product and quantity.

### 8.2 Route metadata

The route/location review identifies a proposed route structure including:

- ROUTE_ID.
- CONTAINER_ID.
- ORIGIN.
- DESTINATION.
- TRANSPORT_MODE.
- DISTANCE_KM.
- ESTIMATED_TRAVEL_HOURS.
- TRANSPORT_COST.
- CURRENCY.
- SOURCE_TYPE.

The review also reports that RAW_ROUTE_INFO is currently empty. The route schema, source ownership and route-to-container relationship require approval before implementation.

### 8.3 Commodity price data

The World Bank monthly workbook is available as benchmark data. It does not establish verified local buyer offers.

A separate local-market or buyer-offer source is required for operational alternative-market comparisons.

### 8.4 Snowflake and dbt

Existing telemetry and product-reference staging work has been documented and tested. However, the recent route integration review identifies a need to reconcile the current main-branch telemetry staging model before building further route or market models.

Do not create duplicate Snowflake tables or dbt models before reviewing the latest team branches and agreeing on the canonical schemas.

---

## 9. Assumptions and Limitations Register

| ID | Assumption or limitation | Required action |
|---|---|---|
| A01 | Global benchmark prices are contextual references, not local buyer offers | Label price source and type |
| A02 | Monthly prices may not reflect the price available at delivery time | Capture observation date and freshness |
| A03 | Product prices may use different units and currencies | Normalize before comparison |
| A04 | Product variety, grade and quality affect price | Capture product and quality attributes |
| A05 | Container metadata is not yet fully matched to telemetry | Resolve container-to-metadata mapping |
| A06 | Route metadata is proposed and RAW_ROUTE_INFO was reported empty | Agree schema and populate validated route data |
| A07 | CONT002–CONT005 routes are illustrative | Do not use as verified operational routes |
| A08 | CONT001 route duration is an estimate | Validate actual journey and delivery constraints |
| A09 | Transport costs are not yet established for all routes | Obtain documented cost inputs |
| A10 | Product-reference values are provisional | Confirm source values and approval status |
| A11 | Remaining usable shelf life may not be directly known | Use only a validated estimation method |
| A12 | Some costs may be unavailable | Display excluded costs and avoid calling the result profit |
| A13 | Buyer offers may expire or have quantity limits | Record validity and acceptance conditions |
| A14 | Simulated GPS is not real GPS | Preserve source-type classification |

---

## 10. Proposed Output of the Alternative-Market Model

A future comparison output should contain:

| Output field | Description |
|---|---|
| CONTAINER_ID | Shipment identifier |
| PRODUCT_NAME | Product being transported |
| CURRENT_DESTINATION | Original destination |
| ALTERNATIVE_DESTINATION | Candidate destination |
| CURRENT_PRICE | Current-market price |
| ALTERNATIVE_PRICE | Alternative-market offer |
| PRICE_SOURCE_TYPE | Benchmark, observed market price or verified buyer offer |
| PRICE_TIMESTAMP | Price observation or offer date |
| QUANTITY | Comparable saleable quantity |
| BASELINE_ROUTE_COST | Cost of the original route |
| ALTERNATIVE_ROUTE_COST | Cost of the alternative route |
| INCREMENTAL_COST | Additional cost caused by changing destination |
| ESTIMATED_TRAVEL_HOURS | Estimated journey duration |
| REMAINING_USABLE_HOURS | Validated remaining usable time, if available |
| ESTIMATED_NET_DIFFERENCE | Estimated financial difference |
| DATA_CONFIDENCE | Completeness and reliability of the inputs |
| FEASIBILITY_STATUS | Feasible, infeasible or requires verification |
| RECOMMENDATION_STATUS | Candidate for review, no benefit or insufficient data |

The model should expose missing or stale inputs instead of producing a misleadingly precise recommendation.

---

## 11. Decisions Requiring Team Confirmation

| Decision | Suggested reviewer | Status |
|---|---|---|
| Canonical container metadata schema | Lav + Manash | Pending |
| Quantity units and supported conversions | Lav + Manash | Pending |
| Local market and buyer-offer data source | Lav + Manash | Pending |
| Price identity, unit, currency and timestamp | Lav + Manash | Pending |
| Benchmark versus local-offer labelling | Lav + Manash + Ankush | Proposed |
| Route identity and route source | Aditya + Manash | Pending |
| Transport-cost source and calculation basis | Lav + Manash | Pending |
| Travel-time source and validation | Aditya + Lav | Pending |
| Remaining usable shelf-life methodology | Lav + responsible data reviewer | Pending |
| Included cost categories and exclusions | Lav + Manash | Pending |
| Recommendation and feasibility rules | All relevant team members | Pending |

No pending decision in this table should be treated as approved until the responsible team members confirm it.

---

## 12. Recommended Next Actions

1. Ask Manash to review the price fields, quantity units, cost inputs and proposed calculation.
2. Ask Aditya to confirm which route and travel-time fields can be supplied reliably by the simulator and which are illustrative.
3. Ask the team to identify a source for verified local market prices or buyer offers.
4. Agree on the baseline route-cost and alternative-route-cost definitions.
5. Resolve container metadata matching before relying on product and quantity attributes.
6. Confirm which product-reference file is canonical and resolve its outstanding value checks.
7. Record team decisions and update this document when assumptions are approved.
8. Implement calculation models only after the required inputs, schemas and business rules are agreed.

---

## 13. Completion Checklist

- [x] Reviewed the existing commodity benchmark dataset description.
- [x] Explained why global benchmark prices are not local buyer offers.
- [x] Documented the required inputs for market comparison.
- [x] Defined proposed current-market and alternative-market value calculations.
- [x] Explained why transport cost and travel time are both required.
- [x] Recorded route, container metadata and product-reference limitations.
- [x] Identified decisions requiring team confirmation.
- [ ] Team approval of assumptions and calculation definitions.
- [ ] Verified local market or buyer-offer data source.
- [ ] Implementation and validation of a working alternative-market model.

**Document status:** Business-logic review prepared. Team approval and model implementation remain pending.
