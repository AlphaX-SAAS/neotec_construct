# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, format_date, getdate, nowdate

from neotec_construct.utils import maths


class ConstructGuarantee(Document):
	def validate(self):
		if getdate(self.expiry_date) < getdate(self.issue_date):
			frappe.throw(_("Expiry cannot be before the issue date."))
		if not self.currency:
			self.currency = frappe.db.get_value("Construct Project", self.project, "currency")
		self.annual_commission = maths.r2(flt(self.amount) * flt(self.commission_pct) / 100)
		self.days_to_expiry = date_diff(self.expiry_date, nowdate())
		if self.status in ("Active", "Extended", "Reduced") and self.days_to_expiry < 0:
			self.status = "Expired"
		self.reducible_to = self._reducible_to()
		self._log_changes()

	def _reducible_to(self):
		if self.guarantee_type != "Advance Payment Guarantee":
			return 0
		if self.direction == "Issued by Us":
			advance = flt(frappe.db.get_value("Construct Project", self.project, "advance_amount"))
			recovered = flt(frappe.db.sql(
				"""select advance_cum from `tabConstruct Valuation` where project=%s and docstatus=1
				order by valuation_no desc limit 1""", self.project)[0][0] if frappe.db.exists(
				"Construct Valuation", {"project": self.project, "docstatus": 1}) else 0)
		elif self.subcontract:
			advance = flt(frappe.db.get_value("Construct Subcontract", self.subcontract, "advance_amount"))
			rows = frappe.db.sql("""select advance_cum from `tabConstruct Sub Valuation` where subcontract=%s and docstatus=1
				order by valuation_no desc limit 1""", self.subcontract)
			recovered = flt(rows[0][0]) if rows else 0
		else:
			return 0
		return maths.guarantee_reducible_to(advance, recovered)

	def _log_changes(self):
		before = self.get_doc_before_save()
		if not before:
			return
		notes = []
		if getdate(before.expiry_date) != getdate(self.expiry_date):
			notes.append(_("Expiry {0} → {1}").format(format_date(before.expiry_date), format_date(self.expiry_date)))
			if self.status == "Active":
				self.status = "Extended"
		if flt(before.amount) != flt(self.amount):
			notes.append(_("Amount {0} → {1}").format(before.amount, self.amount))
			if flt(self.amount) < flt(before.amount) and self.status in ("Active", "Extended"):
				self.status = "Reduced"
		if before.status != self.status and self.status in ("Released", "Claimed"):
			notes.append(_("Status {0}").format(_(self.status)))
			if self.status == "Released" and not self.released_on:
				self.released_on = nowdate()
		if notes:
			stamp = f"{nowdate()} {frappe.session.user}: " + "; ".join(notes)
			self.history = f"{self.history}\n{stamp}" if self.history else stamp
