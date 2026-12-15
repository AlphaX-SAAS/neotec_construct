# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, date_diff, getdate, nowdate

from neotec_construct.utils import common


class ConstructRFI(Document):
	def autoname(self):
		self.rfi_no = common.next_number("Construct RFI", "rfi_no", {"project": self.project})
		self.name = f"{self.project}-RFI-{self.rfi_no:03d}"

	def validate(self):
		if not self.required_by:
			self.required_by = add_days(self.raised_on or nowdate(), cint(common.setting("rfi_default_days", 7)))
		if self.response and self.status == "Open":
			self.status = "Answered"
		if self.status in ("Answered", "Closed") and not self.response:
			frappe.throw(_("Record the response first."))
		if self.status == "Answered" and not self.responded_on:
			self.responded_on = nowdate()
		end = self.responded_on or nowdate()
		self.days_open = max(date_diff(end, self.raised_on or nowdate()), 0)
		self.overdue = 1 if self.status == "Open" and getdate(self.required_by) < getdate(nowdate()) else 0

	@frappe.whitelist()
	def make_variation(self):
		if self.variation:
			return self.variation
		vo = frappe.new_doc("Construct Variation")
		vo.project = self.project
		vo.title = self.subject
		vo.origin = "RFI Response"
		vo.rfi = self.name
		vo.justification = self.response or self.question
		if self.boq_line:
			vo.append("lines", {"action": "Change Quantity", "boq_line": self.boq_line, "qty_change": 0})
		return vo.as_dict()
