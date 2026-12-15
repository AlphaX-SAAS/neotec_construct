# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class ConstructContractTemplate(Document):
	def validate(self):
		if flt(self.retention_cap_pct) and flt(self.retention_cap_pct) > 100:
			frappe.throw(_("Retention cap cannot exceed 100%."))
		if flt(self.advance_full_by_pct) and flt(self.advance_full_by_pct) <= flt(self.advance_start_pct):
			frappe.throw(_("Full recovery point must be above the start point."))
