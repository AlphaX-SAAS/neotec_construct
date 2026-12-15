# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, nowdate


class ConstructHSEObservation(Document):
	def validate(self):
		if self.category != "Incident":
			self.lost_time, self.lost_days, self.recordable = 0, 0, 0
		if cint(self.lost_time):
			self.recordable = 1
			if self.severity in ("Low",):
				self.severity = "High"
		if self.status == "Closed":
			if self.category not in ("Good Practice",) and not self.corrective_action:
				frappe.throw(_("Record the corrective action before closing."))
			self.closed_on = self.closed_on or nowdate()
		else:
			self.closed_on = None

	def after_insert(self):
		if self.category == "Incident" or self.severity in ("High", "Critical"):
			from neotec_construct.utils.notify import alert_team
			alert_team(self.project, _("HSE {0}: {1}").format(_(self.category), self.severity),
			           f"{self.location or ''}<br>{frappe.utils.escape_html(self.description or '')}", self)
