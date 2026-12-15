# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, date_diff, flt, getdate

from neotec_construct.utils import common

EXCUSABLE = ("Employer Risk", "Neutral Event", "Force Majeure", "Exceptional Weather", "Authority Approvals", "Utility Diversions")


class ConstructDelayEvent(Document):
	def validate(self):
		if self.event_end and getdate(self.event_end) < getdate(self.event_start):
			frappe.throw(_("The event cannot end before it starts."))
		window = cint(common.setting("late_notice_days", 28))
		self.late_notice = 1 if self.notice_date and window and date_diff(self.notice_date, self.event_start) > window else 0
		if not self.notice_date and window and date_diff(frappe.utils.nowdate(), self.event_start) > window and self.status == "Draft":
			frappe.msgprint(_("More than {0} days have passed since the event started without a notice.").format(window),
			                indicator="red", title=_("Notice Window"))
		if self.cause == "Contractor Risk" and cint(self.days_granted):
			frappe.throw(_("Contractor-risk delays do not carry an extension of time."))
		if cint(self.days_granted) > cint(self.days_claimed) and cint(self.days_claimed):
			frappe.msgprint(_("Days granted exceed days claimed."), indicator="orange")
		if flt(self.cost_granted) and self.cause in ("Neutral Event", "Exceptional Weather", "Force Majeure"):
			frappe.msgprint(_("This cause normally gives time but not cost."), indicator="orange")

	def before_submit(self):
		if self.status not in ("Granted", "Partly Granted", "Rejected"):
			frappe.throw(_("Record the outcome (Granted, Partly Granted or Rejected) before submitting."))

	def on_submit(self):
		self._apply(cint(self.days_granted) if self.status != "Rejected" else 0)

	def on_cancel(self):
		self._apply(-(cint(self.days_granted) if self.status != "Rejected" else 0))

	def _apply(self, days):
		if not days:
			return
		p = frappe.get_doc("Construct Project", self.project)
		p.extension_days = cint(p.extension_days) + days
		p.flags.ignore_permissions = True
		p.save()
