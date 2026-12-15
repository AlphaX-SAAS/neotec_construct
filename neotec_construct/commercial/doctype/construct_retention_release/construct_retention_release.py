# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from neotec_construct.utils import accounting, maths


class ConstructRetentionRelease(Document):
	def validate(self):
		if self.side == "Client":
			self.customer = frappe.db.get_value("Construct Project", self.project, "customer")
			self.supplier = None
			party = self.customer
		else:
			if not self.supplier:
				frappe.throw(_("Choose the subcontractor."))
			self.customer = None
			party = self.supplier
		stage = frappe.db.get_value("Construct Project", self.project, "stage")
		if stage in ("Tendering", "Mobilising", "Execution", "Suspended") and self.release_stage != "Other":
			frappe.msgprint(_("The project has not reached substantial completion yet."), indicator="orange")
		self.balance_held = accounting.retention_balance(self.project, self.side, party)
		if not flt(self.release_amount) or self.has_value_changed("release_pct"):
			self.release_amount = maths.split_release([self.balance_held], self.release_pct)[0]
		if flt(self.release_amount) <= 0:
			frappe.throw(_("There is no retention to release."))
		if flt(self.release_amount) > flt(self.balance_held) + 0.01:
			frappe.throw(_("Release amount exceeds the retention held ({0}).").format(self.balance_held))

	def on_submit(self):
		self.db_set("journal_entry", accounting.post_retention_release(self))

	def on_cancel(self):
		if self.journal_entry and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			je = frappe.get_doc("Journal Entry", self.journal_entry)
			je.flags.ignore_permissions = True
			je.cancel()
