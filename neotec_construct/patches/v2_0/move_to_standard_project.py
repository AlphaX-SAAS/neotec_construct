"""v2.0: construction data moves from the old "Construct Project" DocType onto the standard ERPNext Project.

For every old Construct Project:
* its linked ERPNext Project (or a new one, if the link is missing) is ticked "Construction Contract";
* all construction values are copied into the ``nc_`` custom fields;
* team and milestone rows, comments, attachments and every Construct document's ``project`` link
  are repointed to the ERPNext Project;
* the old DocType and its table are removed, along with the v1 ``construct_project`` field on Project.

Safe to run more than once.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from neotec_construct import project_fields as pf

LINKED = ("Construct BOQ", "Construct BOQ Line", "Construct Variation", "Construct Guarantee", "Construct Delay Event",
          "Construct Site Diary", "Construct Plant Hire", "Construct HSE Observation", "Construct RFI", "Construct Submittal",
          "Construct NCR", "Construct Snag", "Construct Valuation", "Construct Subcontract", "Construct Sub Valuation",
          "Construct Retention Release")
OLD_STANDARD = {"project_title": "project_name", "customer": "customer", "company": "company", "cost_center": "cost_center",
                "start_date": "expected_start_date", "completion_date": "expected_end_date", "pct_complete": "percent_complete"}


def execute():
	create_custom_fields({"Project": pf.custom_field_defs()}, update=True)
	if frappe.db.table_exists("Construct Project"):
		_move()
	_drop_old()


def _move():
	cols = set(frappe.db.get_table_columns("Construct Project"))
	for r in frappe.db.sql("select * from `tabConstruct Project`", as_dict=True):
		values = {pf.field(k): r.get(k) for k in pf.CUSTOM if k in cols and k not in ("is_construction",)}
		values[pf.field("is_construction")] = 1
		target = r.get("erp_project") if r.get("erp_project") and frappe.db.exists("Project", r.get("erp_project")) else None
		if not target:
			doc = frappe.get_doc({"doctype": "Project", "project_name": r.get("project_title") or r.name, "company": r.company,
			                      "customer": r.customer, "expected_start_date": r.get("start_date"),
			                      "expected_end_date": r.get("completion_date"), "cost_center": r.get("cost_center"),
			                      **{k: v for k, v in values.items() if k not in (pf.field("team"), pf.field("milestones"))}})
			doc.flags.ignore_permissions = doc.flags.ignore_mandatory = doc.flags.ignore_validate = True
			doc.insert()
			target = doc.name
		std = {OLD_STANDARD[k]: r.get(k) for k in OLD_STANDARD if k in cols and r.get(k) not in (None, "") and k != "project_title"}
		values.pop(pf.field("team"), None)
		values.pop(pf.field("milestones"), None)
		frappe.db.set_value("Project", target, {**std, **values, "percent_complete_method": "Manual"}, update_modified=False)
		_repoint(r.name, target)


def _repoint(old, new):
	if old == new:
		return
	for child, field in (("Construct Project Member", "team"), ("Construct Project Milestone", "milestones")):
		frappe.db.sql(f"""update `tab{child}` set parent=%s, parenttype='Project', parentfield=%s
			where parent=%s and parenttype='Construct Project'""", (new, pf.field(field), old))
	for dt in LINKED:
		if frappe.db.table_exists(dt):
			frappe.db.sql(f"update `tab{dt}` set project=%s where project=%s", (new, old))
	frappe.db.sql("""update `tabComment` set reference_doctype='Project', reference_name=%s
		where reference_doctype='Construct Project' and reference_name=%s""", (new, old))
	frappe.db.sql("""update `tabFile` set attached_to_doctype='Project', attached_to_name=%s
		where attached_to_doctype='Construct Project' and attached_to_name=%s""", (new, old))
	frappe.db.sql("""update `tabNotification Log` set document_type='Project', document_name=%s
		where document_type='Construct Project' and document_name=%s""", (new, old))


def _drop_old():
	old_field = frappe.db.get_value("Custom Field", {"dt": "Project", "fieldname": "construct_project"})
	if old_field:
		frappe.delete_doc("Custom Field", old_field, ignore_permissions=True, force=True)
	if frappe.db.exists("DocType", "Construct Project"):
		frappe.delete_doc("DocType", "Construct Project", ignore_permissions=True, force=True, ignore_missing=True)
	if frappe.db.table_exists("Construct Project"):
		frappe.db.sql_ddl("drop table if exists `tabConstruct Project`")
