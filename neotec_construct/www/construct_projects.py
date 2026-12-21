import frappe
from frappe import _

from neotec_construct.utils import common
from neotec_construct.utils.portal import user_customers

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to see your projects."), frappe.PermissionError)
	customers = user_customers()
	context.projects = common.construction_projects(
		{"customer": ("in", customers or [""]), "stage": ("!=", "Cancelled")},
		fields=("name", "project_title", "project_title_ar", "stage", "pct_complete", "pct_planned", "revised_completion_date", "city"))
	context.title = _("My Construction Projects")
	context.show_sidebar = True
