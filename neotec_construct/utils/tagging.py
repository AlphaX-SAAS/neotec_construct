"""BOQ-line cost tagging on ERPNext purchase, stock and journal lines."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt

CHILD_TABLE = {"Material Request": "items", "Purchase Order": "items", "Purchase Receipt": "items",
               "Purchase Invoice": "items", "Stock Entry": "items", "Journal Entry": "accounts"}
DEFAULT_TYPE = {"Material Request": "Material", "Purchase Order": "Material", "Purchase Receipt": "Material",
                "Purchase Invoice": "Material", "Stock Entry": "Material", "Journal Entry": "Overhead"}


def validate_tags(doc, method=None):
	table = CHILD_TABLE.get(doc.doctype)
	if not table:
		return
	rows = [r for r in doc.get(table) or [] if r.get("construct_boq_line")]
	if not rows:
		return
	info = {r.name: r for r in frappe.get_all("Construct BOQ Line", filters={"name": ("in", list({r.construct_boq_line for r in rows}))},
	                                          fields=["name", "project"])}
	erp = {}
	for r in rows:
		line = info.get(r.construct_boq_line)
		if not line:
			frappe.throw(_("Row {0}: BOQ line {1} not found.").format(r.idx, r.construct_boq_line))
		if line.project not in erp:
			erp[line.project] = frappe.db.get_value("Construct Project", line.project, ["erp_project", "cost_center", "stage"], as_dict=True)
		p = erp[line.project]
		if p.stage in ("Closed", "Cancelled"):
			frappe.throw(_("Row {0}: project {1} is {2}.").format(r.idx, line.project, _(p.stage)))
		row_project = r.get("project") or doc.get("project")
		if row_project and p.erp_project and row_project != p.erp_project:
			frappe.throw(_("Row {0}: BOQ line {1} belongs to project {2}, not {3}.").format(r.idx, r.construct_boq_line, p.erp_project, row_project))
		if r.meta.has_field("project") and not r.get("project"):
			r.project = p.erp_project
		if r.meta.has_field("cost_center") and not r.get("cost_center") and p.cost_center:
			r.cost_center = p.cost_center
		if not r.get("construct_cost_type"):
			r.construct_cost_type = DEFAULT_TYPE[doc.doctype]


def on_material_request_change(doc, method=None):
	"""Keep 'requested qty' on build-up material rows in step with submitted Material Requests."""
	lines = {r.construct_boq_line for r in doc.items if r.get("construct_boq_line")}
	for line in lines:
		requested = {r[0]: flt(r[1]) for r in frappe.db.sql("""select i.item_code, sum(i.stock_qty) from `tabMaterial Request Item` i
			join `tabMaterial Request` m on m.name = i.parent
			where m.docstatus = 1 and i.construct_boq_line = %s group by i.item_code""", line)}
		for row in frappe.get_all("Construct Rate Buildup", filters={"parent": line, "parenttype": "Construct BOQ Line", "cost_type": "Material"},
		                          fields=["name", "item"]):
			if row.item:
				frappe.db.set_value("Construct Rate Buildup", row.name, "requested_qty", requested.get(row.item, 0), update_modified=False)
