# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from neotec_construct.construct_projects.doctype.construct_boq.construct_boq import is_locked, section_codes
from neotec_construct.utils import maths
from neotec_construct.utils.boq import rollup_boq

LOCKED_FIELDS = ("qty", "rate", "uom", "line_no", "section_code")


class ConstructBOQLine(Document):
	def autoname(self):
		project = frappe.db.get_value("Construct BOQ", self.boq, "project")
		self.name = f"{project}-{(self.line_no or '').strip()}"

	def validate(self):
		self.line_no = (self.line_no or "").strip()
		self.section_code = (self.section_code or "").strip()
		if not maths.line_no_ok(self.line_no):
			frappe.throw(_("Item number {0} may use letters, digits, '.', '-' and '/'.").format(frappe.bold(self.line_no)))
		if self.section_code not in section_codes(self.boq):
			frappe.throw(_("Section {0} is not defined on {1}.").format(self.section_code, self.boq))
		if frappe.db.exists("Construct BOQ Line", {"boq": self.boq, "line_no": self.line_no, "name": ("!=", self.name)}):
			frappe.throw(_("Item number {0} already exists in this BOQ.").format(self.line_no))
		if self.planned_start and self.planned_end and getdate(self.planned_end) < getdate(self.planned_start):
			frappe.throw(_("Planned finish cannot be before planned start."))
		self._guard_locked()
		if flt(self.qty) < 0:
			frappe.throw(_("Quantity cannot be negative."))
		self.amount = maths.r2(flt(self.qty) * flt(self.rate))
		if not is_locked(self.boq) and self.source == "Original":
			self.original_qty = flt(self.qty)
		self._buildup()
		self._progress_pct()

	def _guard_locked(self):
		if self.is_new() or self.flags.from_variation or not is_locked(self.boq):
			if self.is_new() and is_locked(self.boq) and not self.flags.from_variation:
				frappe.throw(_("The BOQ is approved. New lines come in through a Variation."))
			return
		before = self.get_doc_before_save()
		for f in LOCKED_FIELDS:
			if before and str(before.get(f) or "") != str(self.get(f) or "") and \
					not (f in ("qty", "rate") and flt(before.get(f)) == flt(self.get(f))):
				frappe.throw(_("{0} is frozen on an approved BOQ. Use a Variation.").format(_(self.meta.get_label(f))))

	def _buildup(self):
		rows = []
		for r in self.buildup:
			calc = maths.buildup_row(r.qty_per_unit, r.unit_rate, r.waste_pct, self.qty)
			r.cost_per_unit, r.gross_qty, r.total_cost = calc["cost_per_unit"], calc["gross_qty"], calc["total_cost"]
			rows.append({"cost_type": r.cost_type, "cost_per_unit": r.cost_per_unit})
		if not rows:
			# keep a budget the QS typed directly (no build-up) proportional to quantity
			self.budget_amount = maths.r2(flt(self.budget_rate) * flt(self.qty))
			self.planned_margin = maths.r2(flt(self.amount) - flt(self.budget_amount))
			return
		s = maths.buildup_summary(rows, self.qty, self.rate, self.overhead_pct, self.profit_pct)
		self.budget_rate, self.budget_amount = s["budget_rate"], s["budget_amount"]
		self.suggested_rate, self.planned_margin = s["suggested_rate"], s["planned_margin"]
		bt = s["by_type"]
		self.material_budget, self.labour_budget = bt["Material"], bt["Labour"]
		self.plant_budget, self.subcontract_budget, self.overhead_budget = bt["Plant"], bt["Subcontract"], bt["Overhead"]

	def _progress_pct(self):
		self.pct_complete = round(maths.percent(self.executed_qty, self.qty, 100), 2) if flt(self.qty) else 0
		self.earned_value = maths.r2(flt(self.budget_amount) * flt(self.pct_complete) / 100)

	def on_update(self):
		if not self.flags.skip_rollup:
			rollup_boq(self.boq)

	def on_trash(self):
		if is_locked(self.boq) and not self.flags.from_variation:
			frappe.throw(_("Lines on an approved BOQ cannot be deleted. Omit them through a Variation."))
		if flt(self.executed_qty) or flt(self.valued_qty):
			frappe.throw(_("This line already has site progress or valuations."))

	def after_delete(self):
		rollup_boq(self.boq)

	@frappe.whitelist()
	def make_material_request(self):
		"""Material Request for build-up materials not requested yet (needs an Item on each row)."""
		project = frappe.db.get_value("Construct Project", self.project, ["company", "erp_project", "cost_center"], as_dict=True)
		mr = frappe.new_doc("Material Request")
		mr.material_request_type = "Purchase"
		mr.company = project.company
		mr.schedule_date = self.planned_start or frappe.utils.nowdate()
		for r in self.buildup:
			if r.cost_type != "Material" or not r.item:
				continue
			pending = flt(r.gross_qty) - flt(r.requested_qty)
			if pending <= 0:
				continue
			mr.append("items", {
				"item_code": r.item, "qty": pending, "uom": r.uom or frappe.get_cached_value("Item", r.item, "stock_uom"),
				"schedule_date": mr.schedule_date, "project": project.erp_project, "cost_center": project.cost_center,
				"construct_boq_line": self.name, "construct_cost_type": "Material",
				"description": f"{self.line_no}: {r.resource}",
			})
		if not mr.items:
			frappe.throw(_("Nothing to request: add Items to the material rows or everything is already requested."))
		mr.flags.ignore_mandatory = True
		mr.insert()
		return mr.name
