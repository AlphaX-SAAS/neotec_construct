"""v2.1.1: repair records that still point at the removed "Construct Project" DocType.

Frappe re-imports workspaces, number cards, reports, pages and print formats only when the file's
``modified`` timestamp changes. Sites upgraded to 2.0 kept the 1.x copies of these records, so the
workspace failed with "DocType Construct Project not found". This patch:

1. force re-imports every workspace, number card, report, page and print format shipped by the app;
2. deletes number cards and dashboard charts built on the removed DocType that the app does not ship;
3. repoints any remaining reference (private workspace copies, shortcuts, custom reports, filters)
   from "Construct Project" to the standard "Project".

Safe to run more than once.
"""

import json
import os

import frappe
from frappe.modules.import_file import import_file_by_path

OLD, NEW = "Construct Project", "Project"
FOLDERS = ("workspace", "number_card", "report", "page", "print_format")


def execute():
	_reimport()
	_drop_orphans()
	_repoint()
	frappe.clear_cache()


def _reimport():
	app_path = frappe.get_app_path("neotec_construct")
	for module in os.listdir(app_path):
		for folder in FOLDERS:
			base = os.path.join(app_path, module, folder)
			if not os.path.isdir(base):
				continue
			for name in os.listdir(base):
				path = os.path.join(base, name, f"{name}.json")
				if os.path.exists(path):
					try:
						import_file_by_path(path, force=True)
					except Exception:
						frappe.log_error(title=f"Neotec Construct: re-import failed for {path}")


def _repoint():
	for table, column in (("Workspace Link", "link_to"), ("Workspace Shortcut", "link_to"), ("Workspace Quick List", "document_type"),
	                      ("Report", "ref_doctype"), ("Number Card", "document_type"), ("Dashboard Chart", "document_type")):
		if frappe.db.table_exists(table) and frappe.db.has_column(table, column):
			frappe.db.sql(f"update `tab{table}` set `{column}`=%s where `{column}`=%s", (NEW, OLD))
	# filters saved as JSON text ([["Construct Project", "stage", ...]]) - old field names have no meaning on Project
	for table, columns in (("Number Card", ("filters_json", "dynamic_filters_json")), ("Dashboard Chart", ("filters_json",)),
	                       ("Workspace Shortcut", ("stats_filter",))):
		if not frappe.db.table_exists(table):
			continue
		for column in columns:
			if not frappe.db.has_column(table, column):
				continue
			for name, value in frappe.db.sql(f"select name, `{column}` from `tab{table}` where `{column}` like %s", (f"%{OLD}%",)):
				frappe.db.set_value(table, name, column, _translate_filters(value), update_modified=False)


def _translate_filters(text):
	"""Old project filters become construction-project filters on Project."""
	try:
		rows = json.loads(text or "[]")
	except ValueError:
		return "[]"
	out = [["Project", "nc_is_construction", "=", 1]]
	for row in rows if isinstance(rows, list) else []:
		if isinstance(row, list) and len(row) >= 3 and row[0] == OLD:
			field = row[1]
			mapped = {"stage": "nc_stage", "health_band": "nc_health_band", "customer": "customer", "company": "company"}.get(field)
			if mapped:
				out.append(["Project", mapped, *row[2:]])
		elif isinstance(row, list):
			out.append(row)
	return json.dumps(out)


def _drop_orphans():
	shipped = set()
	app_path = frappe.get_app_path("neotec_construct")
	for module in os.listdir(app_path):
		base = os.path.join(app_path, module, "number_card")
		if os.path.isdir(base):
			for name in os.listdir(base):
				path = os.path.join(base, name, f"{name}.json")
				if os.path.exists(path):
					shipped.add(json.load(open(path)).get("name"))
	for doctype in ("Number Card", "Dashboard Chart"):
		if not frappe.db.table_exists(doctype):
			continue
		for name in frappe.get_all(doctype, filters={"document_type": ("in", (OLD,))}, pluck="name"):
			if name not in shipped:
				frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
