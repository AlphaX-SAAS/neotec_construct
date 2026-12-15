# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, getdate, nowdate

from neotec_construct.utils import common

CODE_STATUS = {"A": "Approved", "B": "Approved as Noted", "C": "Revise and Resubmit", "D": "Rejected"}


class ConstructSubmittal(Document):
	def autoname(self):
		if not self.submittal_no:
			self.submittal_no = common.next_number("Construct Submittal", "submittal_no", {"project": self.project})
		self.revision = cint(self.revision)
		self.name = f"{self.project}-SUB-{self.submittal_no:03d}-R{self.revision}"

	def validate(self):
		if self.consultant_code:
			self.status = CODE_STATUS[self.consultant_code[0]]
			self.reviewed_on = self.reviewed_on or nowdate()
		if self.status == "Submitted" and not self.submitted_on:
			self.submitted_on = nowdate()
		self.order_by = add_days(self.needed_on_site, -cint(self.lead_time_days)) if self.needed_on_site else None
		approved = self.status in ("Approved", "Approved as Noted")
		self.procurement_risk = 1 if (self.order_by and not approved and getdate(self.order_by) <= getdate(add_days(nowdate(), 7))) else 0

	@frappe.whitelist()
	def make_revision(self):
		if self.status not in ("Revise and Resubmit", "Rejected"):
			frappe.throw(_("Only returned submittals are revised."))
		new = frappe.copy_doc(self)
		new.submittal_no, new.revision, new.previous_revision = self.submittal_no, cint(self.revision) + 1, self.name
		new.status, new.consultant_code, new.reviewed_on, new.review_comments, new.submitted_on = "Draft", "", None, "", None
		new.insert()
		self.db_set("status", "Superseded")
		return new.name
