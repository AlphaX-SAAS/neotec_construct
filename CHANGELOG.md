# Changelog

## 2.2.2 — 2026-12-21

### Changed
- The underlying platform is now called simply "ERP" in every label, description, message, report, guide and README.
  Technical names (the `erpnext` app dependency and module paths) are unchanged.

## 2.2.1 — 2026-12-21

### Fixed
- Opening a Construct BOQ failed with "You have an error in your SQL syntax ... near 'lines'": the section summary used
  `lines` as a column alias, which is a reserved word in MariaDB. Renamed to `line_count`.
- `verify_tree.py` now rejects any SQL column alias that is a MariaDB reserved word.

## 2.2.0 — 2026-12-21

### ZATCA-compatible accounting
- **Advance Tax Invoice** (Project button) with VAT on the advance; each valuation recovers it with a **credit note**
  against that invoice and an automatic set-off entry. Replaces the negative "Deduct on Invoice" line (migrated).
- **Delay damages** as a journal entry (outside VAT) or a **credit note** against the valuation invoice.
- **Backcharges** as a journal entry or a **tax invoice to the subcontractor** (Customer linked by Party Link),
  set off against their purchase invoice.
- **Retention VAT timing**: On Invoice (default) or On Release (invoice net of retention, retention tax invoice at
  release), set in Construct Settings and overridable per project until the first valuation.
- Subcontractor advance invoices and debit-note recovery; retention release invoices for both sides.
- **Reverse with Credit Note** on a valuation: no cancelling of cleared invoices; debit notes reinstate recovered advance.
- No negative lines on any standard tax invoice; credit/debit notes always reference the original invoice and carry
  a reason in the field your ZATCA app reads (auto-detected, overridable).
- **ZATCA readiness check** (company/client VAT numbers, national address, VAT template) on Settings and Project;
  optional strict mode blocks the invoice, otherwise it stays a draft with warnings.
- Safe auto-submit: if the ZATCA app rejects an invoice it stays a draft and the valuation still certifies.
- Invoices tagged with a **Construction Purpose** (Works Valuation, Advance, Advance Recovery, Delay Damages,
  Retention Release, Backcharge, Reversal).
- New report **Advance and Retention Ledger** with GL difference column.
- Demo data uses the advance tax invoice flow and gives demo clients a national address.

## 2.1.1 — 2026-12-21

### Fixed
- "DocType Construct Project not found" on the Neotec Construct workspace after upgrading to 2.x. The workspace,
  number cards and reports kept their 1.x copies because their JSON timestamps had not changed, so Frappe skipped
  re-importing them. All shipped JSON now carries a new timestamp.
- New patch `v2_1.repair_stale_references`: force re-imports the app's workspace, number cards, reports, pages and
  print formats; deletes number cards and charts built on the removed DocType; repoints private workspace copies,
  shortcuts, custom reports and saved filters to the standard Project.
- `verify_tree.py` now fails a release whose JSON timestamps are older than the CHANGELOG date
  (`python verify_tree.py --bump` stamps them).

## 2.1.0 — 2026-12-21

### Added
- **Construct Demo Manager** role: the only role that can load or remove demo data (System Manager alone no longer can).
- **Construct Demo Record** log: every record the demo creates is logged; removal deletes exactly those records.
- Remove Demo Data now also removes the demo masters (option to keep them); masters already used by live data are
  never force-deleted and are reported as kept.
- **Lock for Go-Live** (Construct Settings → Demo Data): removes demo data, strips and disables the demo role and
  permanently locks the demo tools; confirmation by typing GO LIVE; recorded on the settings timeline.
- Demo tools hidden everywhere once locked or for users without the role; red banner on demo projects.
- Emergency unlock for the server administrator only: `bench execute neotec_construct.demo.unlock_demo_tools`.

## 2.0.0 — 2026-12-21

### Changed (breaking)
- The separate **Construct Project** DocType is gone. Construction projects are now the **standard ERP Project**
  with a *Construction Contract* tick; their data lives in `nc_` custom fields on a new **Construction** tab.
  Commencement, contract completion, % complete, client, company, cost center and status use the standard fields.
- Every Construct DocType links to `Project` (filtered to construction projects); no second linked project is created.
- Project controller logic moved to `project_hooks.py` (Project doc_events); stage, refresh, cockpit and process map
  buttons appear on the Project form.
- Project, Customer and Supplier dashboards list the construction documents.
- Construct Manager can create and edit Projects; Quantity Surveyor can edit them.

### Added
- Migration patch for v1.x sites: copies every old project onto its ERP Project, repoints all links, team and
  milestone rows, comments, attachments and notifications, then removes the old DocType.
- `verify_tree.py` checks every project key used in code, JS, JSON and print formats against the Project field list.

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

First release of **Neotec Construct**, written from scratch for Frappe/ERP v15 and v16.

### Commercial
- Construct Project with contract templates (FIDIC Red 2017, KSA public works, private lump sum), stage control,
  automatic ERP Project, Cost Center and draft BOQ.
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
