# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from neotec_construct.utils import maths
from neotec_construct.utils.boq import rollup_boq


class ConstructBOQ(Document):
	def validate(self):
		seen = set()
		for row in self.sections:
			row.section_code = (row.section_code or "").strip()
			if not maths.line_no_ok(row.section_code):
				frappe.throw(_("Row {0}: section code {1} may use letters, digits, '.', '-' and '/'.").format(row.idx, row.section_code))
			if row.section_code in seen:
				frappe.throw(_("Section code {0} is repeated.").format(row.section_code))
			seen.add(row.section_code)
		if not self.is_new():
			used = {r[0] for r in frappe.db.sql("select distinct section_code from `tabConstruct BOQ Line` where boq=%s", self.name)}
			missing = used - seen
			if missing:
				frappe.throw(_("Sections {0} still have lines and cannot be removed.").format(", ".join(sorted(missing))))

	def on_update(self):
		if not self.flags.skip_rollup:
			rollup_boq(self.name)

	@frappe.whitelist()
	def approve(self):
		frappe.only_for(("Construct Manager", "System Manager"))
		if self.status == "Approved":
			return
		bad = frappe.get_all("Construct BOQ Line", filters={"boq": self.name, "line_type": "Measured", "qty": ("<=", 0)},
		                     pluck="line_no", limit=20)
		if bad:
			frappe.throw(_("These measured lines have no quantity: {0}").format(", ".join(bad)))
		no_rate = frappe.get_all("Construct BOQ Line", filters={"boq": self.name, "rate": ("<=", 0),
		                         "line_type": ("not in", ("Provisional Sum",))}, pluck="line_no", limit=20)
		if no_rate:
			frappe.msgprint(_("Lines without a contract rate: {0}").format(", ".join(no_rate)), indicator="orange")
		if not frappe.db.count("Construct BOQ Line", {"boq": self.name}):
			frappe.throw(_("Add BOQ lines before approving."))
		frappe.db.sql("update `tabConstruct BOQ Line` set original_qty=qty where boq=%s and source='Original'", self.name)
		self.status = "Approved"
		self.approved_on = now_datetime()
		self.approved_by = frappe.session.user
		self.save()
		from neotec_construct.project_hooks import apply_value_based_terms
		apply_value_based_terms(self.project)
		return self.status

	@frappe.whitelist()
	def reopen(self):
		frappe.only_for(("Construct Manager", "System Manager"))
		if frappe.db.exists("Construct Valuation", {"project": self.project, "docstatus": 1}) or \
				frappe.db.exists("Construct Variation", {"project": self.project, "docstatus": 1}):
			frappe.throw(_("Valuations or variations are already submitted; change the BOQ through a Variation."))
		self.status = "Draft"
		self.approved_on = None
		self.approved_by = None
		self.save()

	@frappe.whitelist()
	def summary(self):
		"""Section-level summary for the BOQ dashboard."""
		return frappe.db.sql(
			"""select section_code, count(*) line_count, sum(amount) contract, sum(budget_amount) budget,
				sum(valued_amount) valued, sum(actual_cost) actual,
				sum(case when amount>0 then amount*pct_complete/100 else 0 end) progress_value
			from `tabConstruct BOQ Line` where boq=%s group by section_code order by section_code""",
			self.name, as_dict=True)


def section_codes(boq: str) -> set:
	return set(frappe.get_all("Construct BOQ Section", filters={"parent": boq, "parenttype": "Construct BOQ"}, pluck="section_code"))


def is_locked(boq: str) -> bool:
	return frappe.db.get_value("Construct BOQ", boq, "status") == "Approved"


def import_lines(boq: str, rows: list[dict]):
	"""Bulk create lines (used by the BOQ paste/import dialog)."""
	frappe.has_permission("Construct BOQ", "write", boq, throw=True)
	created = 0
	for r in rows:
		if not r.get("line_no") or not r.get("description"):
			continue
		doc = frappe.get_doc({"doctype": "Construct BOQ Line", "boq": boq, **{k: r.get(k) for k in (
			"section_code", "line_no", "description", "description_ar", "uom", "qty", "rate", "line_type",
			"planned_start", "planned_end")}})
		doc.qty, doc.rate = flt(doc.qty), flt(doc.rate)
		doc.flags.skip_rollup = True
		doc.insert()
		created += 1
	rollup_boq(boq)
	return created
