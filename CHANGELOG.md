# Changelog

## 1.1.0 — 2026-12-15

### Added
- **Construct Process Map** page: six swimlanes (Client & Engineer, Commercial/QS, Project Controls, Site Execution,
  Quality & HSE, Finance), 12 steps, 4 decisions with Yes/No exits and loop-backs, bilingual step titles,
  one-click open/create chips, NC-01…NC-14 rule tooltips that match the server-side validations, key-outputs strip.
- Live project overlay on the map: pick a project and each step shows done / current / not reached plus live
  counts (diaries, open RFIs/NCRs, valued to date, outstanding, health, SPI/CPI).
- **Demo data** (System Manager): UOMs, item groups, 12 bilingual materials, customers with VAT numbers,
  subcontractors, plant supplier, revenue/cost/VAT accounts, 15% VAT templates, labour rates, and two projects —
  one in execution with ~5 months of diaries, plant, subcontracts, variation, delay event, RFIs, submittals,
  NCR backcharge, HSE, advance, two valuations with invoices, retention journal, part payment, subcontract
  valuation and plant hire invoice; one at tender stage. One-click removal keeps the masters.
- Process Map shortcuts on the workspace, project form, cockpit and settings.

## 1.0.0 — 2026-12-15

First release of **Neotec Construct**, written from scratch for Frappe/ERPNext v15 and v16.

### Commercial
- Construct Project with contract templates (FIDIC Red 2017, KSA public works, private lump sum), stage control,
  automatic ERPNext Project, Cost Center and draft BOQ.
- BOQ with sections, natural item numbering, paste-from-Excel import and approval lock.
- Rate build-ups per BOQ line (material, labour, plant, subcontract, overhead with wastage, overhead and profit),
  suggested sell rate and Material Requests from build-up materials.
- Variations with new lines or quantity changes, cost and margin impact, time extension and RFI link.
- Client valuations with applied vs certified quantities, materials on site, retention with cap, advance recovery
  (start point, rate, full-recovery point), delay damages with cap, VAT and Arabic amount in words.
- Two advance-recovery modes: allocate advance Payment Entries, or deduct on the invoice (prepayment adjustment
  that also reduces the VAT base).
- Subcontracts with client-rate margin check and over-letting warning; subcontract valuations with NCR backcharges.
- Retention release from GL balances (per project and party) for clients and subcontractors.
- Bank guarantee register with expiry alerts, extension log, bank commission and advance-guarantee reduction.
- Delay events with notice-window check and extension of time to the project.

### Site
- Site diary with automatic weather and dust/sandstorm detection (Open-Meteo), labour by trade with Saudi count and
  site Saudisation %, plant hours, quantities done, geo-tagged photos, HSE log and summer midday-ban notice.
- Plant hire with usage from diaries, utilisation, minimum hours, mobilisation/demobilisation and period invoicing.

### Quality & HSE
- RFIs with response clock and one-click variation; submittals with consultant codes A–D, revisions and
  procurement "order-by" risk; NCRs with backcharges; snag list that blocks project close-out; HSE observations
  with LTI/recordable flags, LTIFR and TRIR.

### Control
- Actual cost from tagged Purchase Invoices, Stock Entries and Journal Entries plus GL, commitments from POs and
  subcontracts, forecast at completion per line, earned value (EV, PV, CPI, SPI, EAC, TCPI) and S-curves.
- Cash-flow forecast with payment lags and peak funding need.
- Project health score (0–100) with plain-language drivers, refreshed daily.
- Construct Cockpit page, 11 script reports, 6 number cards, workspace, client portal, bilingual print formats.
- Neotec AI narratives (any OpenAI-compatible endpoint or Anthropic) with rule-based fallback.
