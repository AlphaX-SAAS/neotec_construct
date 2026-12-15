# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate

from neotec_construct.utils import common, maths
from neotec_construct.utils.progress import hours_in_period, refresh_plant


class ConstructPlantHire(Document):
	def validate(self):
		common.ensure_editable_project(self.project)
		if self.ownership == "Hired" and not self.supplier:
			frappe.throw(_("A hired machine needs a supplier."))
		if self.off_hire_date and getdate(self.off_hire_date) < getdate(self.on_hire_date):
			frappe.throw(_("Off-hire cannot be before on-hire."))
		if self.boq_line and frappe.db.get_value("Construct BOQ Line", self.boq_line, "project") != self.project:
			frappe.throw(_("The BOQ line belongs to another project."))
		if not self.currency:
			self.currency = frappe.db.get_value("Construct Project", self.project, "currency")
		self.status = "Off Hired" if self.off_hire_date else "On Hire"

	def on_submit(self):
		refresh_plant([self.name])

	def on_update_after_submit(self):
		if self.off_hire_date:
			last = frappe.db.sql("""select max(d.diary_date) from `tabConstruct Diary Plant` p
				join `tabConstruct Site Diary` d on d.name=p.parent where d.docstatus=1 and p.plant_hire=%s""", self.name)[0][0]
			if last and getdate(self.off_hire_date) < getdate(last):
				frappe.throw(_("Site diaries record this machine working on {0}, after the off-hire date.").format(last))
			if self.billed_to and getdate(self.off_hire_date) < getdate(self.billed_to):
				frappe.throw(_("Hire is already invoiced up to {0}.").format(self.billed_to))
		self.db_set("status", "Off Hired" if self.off_hire_date else "On Hire")
		refresh_plant([self.name])

	def before_cancel(self):
		if any(r.purchase_invoice and frappe.db.get_value("Purchase Invoice", r.purchase_invoice, "docstatus") in (0, 1)
		       for r in self.billing):
			frappe.throw(_("Cancel the hire invoices first."))
		if frappe.db.sql("""select 1 from `tabConstruct Diary Plant` p join `tabConstruct Site Diary` d on d.name=p.parent
				where d.docstatus=1 and p.plant_hire=%s limit 1""", self.name):
			frappe.throw(_("Submitted site diaries use this hire."))

	# ------------------------------------------------------------------ billing
	def _period(self, upto):
		start = add_days(self.billed_to, 1) if self.billed_to else getdate(self.on_hire_date)
		end = getdate(upto or nowdate())
		if self.off_hire_date:
			end = min(end, getdate(self.off_hire_date))
		if end < getdate(start):
			frappe.throw(_("Nothing to bill: hire is invoiced up to {0}.").format(self.billed_to))
		return getdate(start), end

	@frappe.whitelist()
	def preview_charge(self, upto=None):
		start, end = self._period(upto)
		days = date_diff(end, start) + 1
		worked = hours_in_period(self.name, start, end)
		calc = maths.plant_charge(self.basis, self.rate, days, worked, self.min_hours_per_day, self.hours_per_day)
		extras = 0.0
		if not self.billing:
			extras += flt(self.mobilisation_charge)
		if self.off_hire_date and end >= getdate(self.off_hire_date):
			extras += flt(self.demobilisation_charge)
		calc.update({"from": str(start), "to": str(end), "days": days, "hours_worked": worked,
		             "extras": maths.r2(extras), "total": maths.r2(calc["amount"] + extras)})
		return calc

	@frappe.whitelist()
	def make_invoice(self, upto=None):
		if self.docstatus != 1 or self.ownership != "Hired":
			frappe.throw(_("Only submitted hires from a supplier are invoiced."))
		calc = self.preview_charge(upto)
		if calc["total"] <= 0:
			frappe.throw(_("The charge for this period is zero."))
		project = common.project_row(self.project, ["company", "erp_project", "cost_center"])
		item = common.require_setting("plant_hire_item", "Plant Hire Item")
		pi = frappe.new_doc("Purchase Invoice")
		pi.supplier = self.supplier
		pi.company = project.company
		pi.posting_date = nowdate()
		pi.bill_date = calc["to"]
		pi.currency = self.currency or pi.currency
		pi.project = project.erp_project
		pi.construct_plant_hire = self.name
		desc = f"{self.plant_type} {self.plate_no or ''} {calc['from']} → {calc['to']} ({calc['qty']} {calc['uom']})"
		pi.append("items", {
			"item_code": item, "qty": 1, "rate": calc["total"], "description": desc,
			"project": project.erp_project, "cost_center": project.cost_center,
			"construct_boq_line": self.boq_line, "construct_cost_type": "Plant",
		})
		tmpl = common.setting("purchase_taxes_template")
		if tmpl:
			pi.taxes_and_charges = tmpl
			pi.set_taxes()
		pi.set_missing_values()
		pi.insert()
		if cint(common.setting("auto_submit_invoices")):
			pi.submit()
		self.append("billing", {"period_from": calc["from"], "period_to": calc["to"], "qty": calc["qty"],
		                        "uom": calc["uom"], "amount": calc["total"], "purchase_invoice": pi.name})
		self.billed_to = calc["to"]
		self.billed_amount = maths.r2(flt(self.billed_amount) + calc["total"])
		self.flags.ignore_validate_update_after_submit = True
		self.save()
		return pi.name


def release_billing(pi_name: str):
	"""Purchase invoice cancelled/deleted: reopen the billed period."""
	for row in frappe.get_all("Construct Plant Hire Billing", filters={"purchase_invoice": pi_name},
	                          fields=["name", "parent", "amount"]):
		hire = frappe.get_doc("Construct Plant Hire", row.parent)
		hire.billing = [b for b in hire.billing if b.name != row.name]
		hire.billed_to = max((getdate(b.period_to) for b in hire.billing), default=None)
		hire.billed_amount = maths.r2(sum(flt(b.amount) for b in hire.billing))
		hire.flags.ignore_validate_update_after_submit = True
		hire.save(ignore_permissions=True)
