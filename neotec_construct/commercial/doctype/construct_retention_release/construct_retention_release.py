# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from neotec_construct.utils import accounting, common, maths


class ConstructRetentionRelease(Document):
	def validate(self):
		if self.side == "Client":
			self.customer = common.project_value(self.project, "customer")
			self.supplier = None
			party = self.customer
		else:
			if self.subcontract:
				self.supplier = frappe.db.get_value("Construct Subcontract", self.subcontract, "supplier")
			if not self.supplier:
				frappe.throw(_("Choose the subcontractor."))
			self.customer = None
			party = self.supplier
		stage = common.project_value(self.project, "stage")
		if stage in ("Tendering", "Mobilising", "Execution", "Suspended") and self.release_stage != "Other":
			frappe.msgprint(_("The project has not reached substantial completion yet."), indicator="orange")
		if self.docstatus == 0:
			self.retention_timing = accounting.retention_timing(self.project)
		self.balance_held = accounting.retention_balance(self.project, self.side, party,
		                                                 self.subcontract if self.side == "Subcontractor" else None)
		if not flt(self.release_amount) or self.has_value_changed("release_pct"):
			self.release_amount = maths.split_release([self.balance_held], self.release_pct)[0]
		if flt(self.release_amount) <= 0:
			frappe.throw(_("There is no retention to release."))
		if flt(self.release_amount) > flt(self.balance_held) + 0.01:
			frappe.throw(_("Release amount exceeds the retention held ({0}).").format(self.balance_held))

	def on_submit(self):
		je, si, pi = accounting.post_retention_release(self)
		self.db_set({"journal_entry": je, "sales_invoice": si, "purchase_invoice": pi})

	def before_cancel(self):
		if self.sales_invoice and frappe.db.get_value("Sales Invoice", self.sales_invoice, "docstatus") == 1:
			frappe.throw(_("Retention tax invoice {0} is submitted; issue a credit note for it (a cleared invoice cannot be "
			               "cancelled), then cancel this release.").format(self.sales_invoice))
		if self.purchase_invoice and frappe.db.get_value("Purchase Invoice", self.purchase_invoice, "docstatus") == 1:
			frappe.throw(_("Cancel the subcontractor's retention invoice {0} first.").format(self.purchase_invoice))

	def on_cancel(self):
		if self.journal_entry and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			je = frappe.get_doc("Journal Entry", self.journal_entry)
			je.flags.ignore_permissions = True
			je.cancel()
		accounting.drop_draft("Sales Invoice", self.sales_invoice)
		accounting.drop_draft("Purchase Invoice", self.purchase_invoice)
