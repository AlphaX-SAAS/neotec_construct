"""v2.2: ZATCA-compatible accounting.

* "Deduct on Invoice" (negative advance line) is retired: such sites move to "Advance Tax Invoice (ZATCA)".
* Existing construction invoices get their purpose (Works Valuation) so the new hooks recognise them.
* Existing valuations, subcontract valuations and retention releases are marked "On Invoice" retention VAT
  (the only behaviour before 2.2).
* New default accounts/items (unbilled retention, retention and backcharge items) and ZATCA app detection.
"""

import frappe


def execute():
	s = frappe.get_single("Construct Settings")
	if s.get("advance_mode") in (None, "", "Deduct on Invoice"):
		frappe.db.set_single_value("Construct Settings", "advance_mode",
		                           "Advance Tax Invoice (ZATCA)" if s.get("advance_mode") == "Deduct on Invoice" else
		                           ("Allocate Advance Payments" if frappe.db.exists("Construct Valuation", {"docstatus": 1})
		                            else "Advance Tax Invoice (ZATCA)"))
	for field, default in (("retention_vat_timing", "On Invoice"), ("ld_treatment", "Journal Entry (outside VAT)"),
	                       ("backcharge_treatment", "Journal Entry (outside VAT)")):
		if not s.get(field):
			frappe.db.set_single_value("Construct Settings", field, default)
	if frappe.db.has_column("Sales Invoice", "construct_purpose"):
		frappe.db.sql("""update `tabSales Invoice` set construct_purpose='Works Valuation'
			where ifnull(construct_valuation,'')!='' and ifnull(construct_purpose,'')='' and is_return=0""")
	if frappe.db.has_column("Purchase Invoice", "construct_purpose"):
		frappe.db.sql("""update `tabPurchase Invoice` set construct_purpose='Works Valuation'
			where ifnull(construct_sub_valuation,'')!='' and ifnull(construct_purpose,'')='' and is_return=0""")
	for dt in ("Construct Valuation", "Construct Sub Valuation", "Construct Retention Release"):
		if frappe.db.has_column(dt, "retention_timing"):
			frappe.db.sql(f"update `tab{dt}` set retention_timing='On Invoice' where ifnull(retention_timing,'')=''")
	company = s.company or frappe.defaults.get_global_default("company")
	if company:
		try:
			from neotec_construct.install import create_accounting_defaults
			create_accounting_defaults(company)
		except Exception:
			frappe.log_error(title="Neotec Construct v2.2: defaults not created")
