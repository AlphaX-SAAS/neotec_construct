import frappe
from frappe import _

from neotec_construct.utils import common
from neotec_construct.utils.portal import require_project

no_cache = 1


def get_context(context):
	name = frappe.form_dict.get("name")
	if frappe.session.user == "Guest" or not name:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	require_project(name)
	p = common.project_row(name, ["name", "project_title", "project_title_ar", "stage", "pct_complete",
	                        "pct_planned", "start_date", "revised_completion_date", "extension_days", "revised_value",
	                        "valued_to_date", "currency", "city"])
	context.p = p
	context.valuations = frappe.get_all("Construct Valuation", filters={"project": name, "docstatus": 1},
	                                    fields=["valuation_no", "period_to", "gross_this", "total_payable", "status", "outstanding"],
	                                    order_by="valuation_no desc", ignore_permissions=True)
	context.milestones = frappe.get_all("Construct Project Milestone", filters={"parent": name, "parenttype": "Project", "parentfield": "nc_milestones"},
	                                    fields=["milestone", "planned_date", "forecast_date", "actual_date", "status"],
	                                    order_by="idx", ignore_permissions=True)
	context.photos = frappe.db.sql("""select ph.image, ph.caption, d.diary_date from `tabConstruct Diary Photo` ph
		join `tabConstruct Site Diary` d on d.name = ph.parent where d.project=%s and d.docstatus=1
		order by d.diary_date desc, ph.idx limit 12""", name, as_dict=True)
	context.variations = frappe.get_all("Construct Variation", filters={"project": name, "docstatus": 1},
	                                    fields=["vo_no", "title", "value_change", "time_extension_days"], order_by="vo_no",
	                                    ignore_permissions=True)
	context.title = p.project_title
	context.show_sidebar = True
	context.parents = [{"route": "/construct-projects", "title": _("My Construction Projects")}]
