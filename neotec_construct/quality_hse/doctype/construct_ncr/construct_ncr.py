# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate

from neotec_construct.utils import common


class ConstructNCR(Document):
	def autoname(self):
		self.ncr_no = common.next_number("Construct NCR", "ncr_no", {"project": self.project})
		self.name = f"{self.project}-NCR-{self.ncr_no:03d}"

	def validate(self):
		if self.responsible != "Subcontractor":
			self.subcontract, self.backcharge_amount = None, 0
		elif self.subcontract and frappe.db.get_value("Construct Subcontract", self.subcontract, "project") != self.project:
			frappe.throw(_("The subcontract belongs to another project."))
		if flt(self.backcharge_amount) < 0:
			frappe.throw(_("Backcharge cannot be negative."))
		if self.backcharged_in and self.has_value_changed("backcharge_amount"):
			frappe.throw(_("Already deducted in {0}; cancel that valuation to change the amount.").format(self.backcharged_in))
		if self.status in ("Verified", "Closed"):
			if not self.corrective_action:
				frappe.throw(_("Record the corrective action first."))
			self.verified_by = self.verified_by or frappe.session.user
		if self.status == "Closed":
			self.closed_on = self.closed_on or nowdate()
		else:
			self.closed_on = None
