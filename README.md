<div align="center">

<img src="neotec_construct/public/images/neotec-construct.svg" width="72" alt="Neotec Construct">

# Neotec Construct · نيوتك للمقاولات

**Construction contracting on ERPNext for Saudi Arabia and the GCC**

BOQ & rate build-ups · Variations & EOT · Bank guarantees · Site diaries with live weather & Saudisation · Plant hire ·
RFIs, submittals, NCRs, snags & HSE · Client & subcontract valuations with retention, advance recovery, delay damages & VAT ·
Earned value, S-curves, cash-flow forecast · Project health score · Neotec AI narratives · Client portal

![Frappe](https://img.shields.io/badge/Frappe-v15%20%7C%20v16-0089FF) ![ERPNext](https://img.shields.io/badge/ERPNext-v15%20%7C%20v16-2F9E44) ![Version](https://img.shields.io/badge/version-2.2.0-0f2a44)

Neotec · support@neotec.ai

</div>

---

## What it does

| Area | Highlights |
|---|---|
| **Projects & contracts** | Contract templates (FIDIC Red 2017, KSA public works, private lump sum), runs on the **standard ERPNext Project** (tick *Construction Contract*), stage control Tendering → Mobilising → Execution → Substantial Completion → Defects Period → Closed, automatic Cost Center + draft BOQ, team & milestones |
| **BOQ** | Sections by discipline, natural item numbering (A.2 < A.10), paste from Excel, approval lock, rate build-up per line (material / labour / plant / subcontract / overhead with wastage), suggested sell rate, Material Requests from build-up materials |
| **Variations & time** | New lines or quantity changes, value / cost / margin impact, time extension, raised from RFIs; Delay Events with cause, 28-day notice check, days & cost granted → revised completion |
| **Guarantees** | Bid, performance, advance-payment, retention and warranty bonds; expiry alerts (30/14/7/3/1 days), extension log, bank commission, advance guarantee "reducible to" figure |
| **Site** | Daily diary: automatic weather + dust/sandstorm detection, labour by trade with Saudi count and site Saudisation %, plant hours, quantities done (BOQ progress), geo-tagged photos, HSE log, summer midday-ban notice, copy-from-yesterday, executive summary |
| **Plant hire** | Hour/day/week/month rates, minimum hours, mob/demob, usage and utilisation from diaries, period invoicing to Purchase Invoices without double billing |
| **Quality & HSE** | RFIs with response clock; submittals with consultant codes A–D, revisions, procurement *order-by* risk; NCRs with backcharges that flow into subcontract valuations; snag list that blocks close-out; HSE observations with LTI/recordable, LTIFR & TRIR |
| **Client valuations** | Applied vs certified quantities, materials on site, retention with cap, advance recovery (start, rate, full-recovery point), delay damages with cap, VAT, Arabic amount in words, bilingual certificate print |
| **Subcontracts** | Client-rate margin check, over-letting warning, subcontract valuations on the same maths with NCR backcharges |
| **Accounting** | Sales/Purchase Invoices per valuation (draft by default for ZATCA review), retention & deductions journals, retention release from GL balances per project and party, status Certified → Invoiced → Partly Paid → Paid |
| **Control** | Actual cost from tagged PIs, Stock Entries and Journals + GL; commitments from POs & subcontracts; forecast at completion per line; EV, PV, CPI, SPI, EAC, TCPI; S-curve; cash-flow forecast with peak funding |
| **Health** | 0–100 score with plain-language drivers (programme, cost, overdue RFIs, open NCRs, expiring guarantees, LTIs, missing diaries, unapproved variations), refreshed daily |
| **AI** | Diary summaries and weekly project narratives (English, Arabic or bilingual) through any OpenAI-compatible endpoint or Anthropic; rule-based fallback when AI is off |
| **Portal** | `/construct-projects` for clients: progress vs plan, milestones, valuations, approved variations, latest site photos |

## Process map

**Construct Process Map** (`/app/construct-process-map`) shows the contractor cycle in six swimlanes, from contract award
to retention release, with decisions (BOQ approved? change or delay? engineer certifies? snags cleared?) and loop-backs.
Each step opens or creates the right document, and NC codes show the rule the server enforces. Choose a project to see
which steps are done, where the project is now, and live counts for each step.

## Demo data (pre-sales only)

Demo data is for showing the product to a prospective customer, and it is locked behind its own role.

| Control | What it does |
|---|---|
| **Construct Demo Manager** role | The only role that sees and runs the demo tools (Construct Settings → *Demo Data*, Process Map menu). System Manager alone cannot. Assigned to nobody on install: give it to your pre-sales user. |
| **Load Demo Data** | Masters (UOMs, item groups, 12 bilingual materials, customers with VAT numbers, subcontractors, plant supplier, revenue/cost/VAT accounts, 15% VAT templates, labour rates) and two projects: `DEMO-NKV` in execution with five months of history, `DEMO-RBG` at tender stage. Demo projects show a red *Demonstration data* banner. |
| **Construct Demo Record** | Log of every record the demo created, so removal takes away exactly what the demo added and nothing else. |
| **Remove Demo Data** | Cancels and deletes the demo projects and everything posted for them, then the demo masters (optionally kept). A master the customer has started using is never force-deleted; it is listed as kept with the reason. |
| **Lock for Go-Live** | Removes the demo data (optional), takes the role away from every user, disables it and locks the tools. The lock cannot be undone from the screen; type *GO LIVE* to confirm. |

Emergency unlock (server administrator only): `bench --site <site> execute neotec_construct.demo.unlock_demo_tools`.
The company needs default receivable, payable and bank/cash accounts before loading.

## One project record: the standard ERPNext Project

There is no separate construction project DocType. A construction job is an ordinary ERPNext **Project** with
**Construction Contract** ticked; everything Neotec Construct needs sits on a **Construction** tab of the Project
form as custom fields prefixed `nc_`, and every Construct document links to `Project` directly.

| On the Project | Field |
|---|---|
| Title, client, company, cost center | standard `project_name`, `customer`, `company`, `cost_center` |
| Commencement / contract completion | standard `expected_start_date` / `expected_end_date` |
| Physical progress | standard `percent_complete` (method set to Manual) |
| Status | standard `status`, kept in step with the construction stage |
| Everything else (stage, contract template, values, retention, advance, delay damages, site, health, team, milestones, BOQ) | `nc_*` custom fields, listed in `neotec_construct/project_fields.py` |

Projects without the tick behave exactly as plain ERPNext projects. Upgrading from v1.x moves existing records
automatically (patch `v2_0.move_to_standard_project`).

## Modules and DocTypes (33)

| Module | DocTypes |
|---|---|
| Construct Setup | Construct Settings · Construct Labour Trade · Construct Contract Template · Construct Demo Record |
| Construct Projects | Project Member and Project Milestone (child tables on the standard Project) · Construct BOQ (+ Section) · Construct BOQ Line (+ Rate Buildup) · Construct Variation (+ Line) · Construct Guarantee · Construct Delay Event |
| Site Management | Construct Site Diary (+ Labour, Plant, Progress, Photo) · Construct Plant Hire (+ Billing) |
| Quality HSE | Construct HSE Observation · Construct RFI · Construct Submittal · Construct NCR · Construct Snag |
| Commercial | Construct Valuation (+ Line) · Construct Subcontract (+ Line) · Construct Sub Valuation (+ Line) · Construct Retention Release |

Every DocType carries the `Construct` prefix so the app can sit beside other construction apps on the same site.

## Installation

### Frappe Cloud
1. Push this folder to a GitHub repository (branches `version-15` and `version-16` can point to the same code).
2. Frappe Cloud → Bench → **Apps → Add App → From GitHub**, pick the branch for your bench.
3. Deploy, then install **Neotec Construct** on the site. Migrations run on every push.

### Self-hosted bench
```bash
bench get-app https://github.com/<you>/neotec_construct --branch version-15
bench --site your.site install-app neotec_construct
bench --site your.site migrate
```

On install the app creates roles (Construct Manager, Quantity Surveyor, Site Engineer, HSE Officer, QA/QC Engineer),
read access for those roles to the ERPNext masters they pick from, custom fields for BOQ cost tagging and invoice links,
16 bilingual labour trades, three contract templates and the *Construction* project type. If ERPNext is already set up,
it also creates the retention, advance, delay-damages and backcharge accounts and the four service items.

## First-time setup

1. **Construct Settings** → choose the company → **Create Default Accounts and Items**. Pick the VAT templates (15%).
2. Choose **Advance Handling** (*Advance Tax Invoice (ZATCA)*, recommended, or *Allocate Advance Payments*), **Retention VAT Timing**, **Delay Damages** and **Backcharge Treatment**, then click **Check ZATCA Readiness**.
3. Leave **Submit Invoices Automatically** off if your ZATCA app should clear invoices after accounts review.
4. Set labour trade rates, and review the contract templates against your actual contracts.

## How a project runs

1. Create a standard **Project**, tick **Construction Contract**, set client, Expected Start / End and a contract template → Cost Center and draft BOQ are created.
2. Build the **BOQ** (paste from Excel), add rate build-ups, **Approve** → quantities and rates are frozen.
3. Move to **Execution**. Site engineers submit **Site Diaries** daily; quantities done update BOQ progress.
4. Tag purchases, stock issues and journals to **BOQ lines**; hire plant through **Plant Hire**; let packages as **Subcontracts**.
5. Each month the QS raises a **Valuation** → Sales Invoice (draft) → on submit, retention & deductions journal.
6. Subcontractors get **Sub Valuations** → Purchase Invoice → retention journal, NCR backcharges recovered.
7. Changes come in through **Variations** and **Delay Events**; RFIs, submittals, NCRs and HSE are tracked alongside.
8. Watch the **Construct Cockpit**, Portfolio Health and Project Cost Status reports.
9. **Substantial Completion** starts the defects period; release retention; verify snags; **Close**.

## Accounting entries (ZATCA-compatible)

Neotec Construct raises ordinary ERPNext Sales Invoices; your ZATCA app (any of them) reports or clears them on
submit. Standard tax invoices never carry negative lines: every adjustment is a credit note or debit note that
points back to the original invoice, with a reason written to the field your ZATCA app reads.

| Event | Entry |
|---|---|
| Advance (client) | **Advance Tax Invoice** from the Project: Dr Debtors / Cr Customer Advances + VAT |
| Valuation | **Tax Invoice**: works this period by BOQ section (net of retention when VAT is on release) + VAT |
| Retention, VAT on invoice | JE Dr Retention Receivable (client) / Cr Debtors against the invoice |
| Retention, VAT on release | JE Dr Unbilled Retention / Cr Contract Revenue; at release a **Retention Tax Invoice** with VAT |
| Advance recovery | **Credit Note** against the advance tax invoice (VAT reversed) + automatic set-off JE to the valuation invoice. Or, in *Allocate* mode, advance Payment Entries allocated on the invoice |
| Delay damages | JE Dr Delay Damages / Cr Debtors (outside VAT) **or** a **Credit Note** against the valuation invoice |
| Wrong valuation | **Reverse with Credit Note** (plus debit notes reinstating recovered advance) - a cleared invoice is never cancelled |
| Subcontractor advance | Purchase Invoice for their advance tax invoice -> Advances to Subcontractors |
| Sub valuation | Purchase Invoice per BOQ line (net of retention when VAT is on release) |
| Sub retention | JE Dr Creditors / Cr Retention Payable, or (on release) Dr Cost / Cr Unbilled Retention Payable |
| Sub advance recovery | Debit Note (purchase return) against their advance invoice + set-off JE |
| Backcharges | JE Dr Creditors / Cr Backcharge Recovery **or** a **Tax Invoice to the subcontractor** (linked Customer) set off against their bill |
| Retention release | JE (VAT on invoice) or retention tax invoice / subcontractor retention invoice (VAT on release) |

Settings: *Advance Handling*, *Retention VAT Timing* (per project override), *Delay Damages Treatment*,
*Backcharge Treatment*, *Submit Invoices Automatically* (if your ZATCA app rejects an invoice it stays a draft and
the valuation is not blocked), *Credit Note Reason Field* (auto-detected), *Check ZATCA Readiness* (seller/buyer VAT
numbers and national addresses). The **Advance and Retention Ledger** report ties advance and retention per project
and party back to the documents and the General Ledger.

## Roles

| Role | Scope |
|---|---|
| Construct Manager | Everything, stage changes, BOQ approval, submit variations |
| Quantity Surveyor | BOQ, valuations, subcontracts, plant hire, retention releases |
| Site Engineer | Site diaries, RFIs, NCRs, snags, delay events — only on projects where they are in the team |
| HSE Officer | HSE observations; team projects only |
| QA/QC Engineer | RFIs, submittals, NCRs, snags; team projects only |
| Construct Demo Manager | Load and remove demo data, lock for go-live. Pre-sales only; disabled by the go-live lock |

## Reports

Portfolio Health · Project Cost Status · Construct S-Curve · Cash Flow Forecast · Valuation Register · Retention Register ·
Subcontract Liability · Advance and Retention Ledger · Plant Utilisation · Manpower and Saudisation · HSE Statistics · Guarantee Register

## Development

```bash
python verify_tree.py                     # structural guard (DocTypes, links, controllers, hooks, JS calls)
pytest neotec_construct/tests             # pure maths, no site needed
ruff check .
```

All money and progress rules live in `neotec_construct/utils/maths.py` (no Frappe imports).

---
© 2026 Neotec. Proprietary — see `license.txt`. Support: support@neotec.ai
