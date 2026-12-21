# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

ACCOUNT_FIELDS = ("retention_receivable_account", "retention_payable_account", "ld_account", "backcharge_account",
                  "customer_advance_account", "supplier_advance_account", "unbilled_retention_account",
                  "unbilled_retention_payable_account")


class ConstructSettings(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.demo_locked and not self.demo_locked:
			frappe.throw(_("The go-live lock cannot be removed here. Ask the server administrator."), frappe.PermissionError)
		if self.company:
			for f in ACCOUNT_FIELDS:
				acc = self.get(f)
				if acc and frappe.db.get_value("Account", acc, "company") != self.company:
					frappe.throw(_("{0} does not belong to {1}.").format(acc, self.company))
		if self.retention_receivable_account and \
				frappe.db.get_value("Account", self.retention_receivable_account, "account_type") != "Receivable":
			frappe.throw(_("Retention Receivable must be a Receivable account so the balance is tracked per client."))
		if self.retention_payable_account and \
				frappe.db.get_value("Account", self.retention_payable_account, "account_type") != "Payable":
			frappe.throw(_("Retention Payable must be a Payable account so the balance is tracked per subcontractor."))
		if self.ai_enabled and not (self.ai_model and self.ai_base_url):
			frappe.throw(_("Set the AI model and base URL, or switch AI off."))

	@frappe.whitelist()
	def create_defaults(self):
		frappe.only_for(("System Manager", "Construct Manager"))
		from neotec_construct.install import create_accounting_defaults
		company = self.company or frappe.defaults.get_global_default("company")
		if not company:
			frappe.throw(_("Choose the default company first."))
		created = create_accounting_defaults(company, force=True)
		return created

	@frappe.whitelist()
	def check_zatca(self):
		from neotec_construct.utils.zatca import check_readiness, detect
		d = detect()
		if d["app"] and d["app"] != self.zatca_app:
			self.db_set("zatca_app", d["app"])
		if d["reason_field"] and not self.credit_note_reason_field:
			self.db_set("credit_note_reason_field", d["reason_field"])
		return check_readiness()

	@frappe.whitelist()
	def test_ai(self):
		from neotec_construct.ai import complete
		return complete("Reply with the single word: ready", max_tokens=10)
