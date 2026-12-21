from neotec_construct import __version__ as app_version  # noqa: F401

app_name = "neotec_construct"
app_title = "Neotec Construct"
app_publisher = "Neotec"
app_description = (
	"Construction contracting on the standard ERPNext Project for KSA/GCC: BOQs with rate build-ups, variations, delay events, "
	"bank guarantees, site diaries with weather and Saudisation, plant hire, HSE, RFIs, submittals, NCRs, snags, "
	"client valuations and subcontract valuations with retention, advance recovery and delay damages, earned value, "
	"cash-flow forecast, project health scoring and AI narratives."
)
app_email = "support@neotec.ai"
app_license = "Proprietary"
required_apps = ["frappe", "erpnext"]

add_to_apps_screen = [
	{
		"name": "neotec_construct",
		"logo": "/assets/neotec_construct/images/neotec-construct.svg",
		"title": "Neotec Construct",
		"route": "/app/neotec-construct",
		"has_permission": "neotec_construct.utils.permissions.has_app_permission",
	}
]

app_include_css = "/assets/neotec_construct/css/neotec_construct.css"
app_include_js = "/assets/neotec_construct/js/neotec_construct.js"
web_include_css = "/assets/neotec_construct/css/construct_portal.css"

_tag_js = "public/js/cost_tagging.js"
doctype_js = {
	"Project": "public/js/project.js",
	"Material Request": _tag_js,
	"Purchase Order": _tag_js,
	"Purchase Receipt": _tag_js,
	"Purchase Invoice": _tag_js,
	"Stock Entry": _tag_js,
	"Journal Entry": _tag_js,
}

override_doctype_dashboards = {
	"Project": "neotec_construct.overrides.dashboards.project",
	"Customer": "neotec_construct.overrides.dashboards.customer",
	"Supplier": "neotec_construct.overrides.dashboards.supplier",
}

before_install = "neotec_construct.install.before_install"
after_install = "neotec_construct.install.after_install"
after_migrate = "neotec_construct.install.after_migrate"
before_uninstall = "neotec_construct.install.before_uninstall"

portal_menu_items = [
	{"title": "My Construction Projects", "route": "/construct-projects", "role": "Customer"},
]

_perm = "neotec_construct.utils.permissions"
PROJECT_SCOPED = (
	"Project", "Construct BOQ", "Construct BOQ Line", "Construct Variation", "Construct Guarantee",
	"Construct Delay Event", "Construct Site Diary", "Construct Plant Hire", "Construct HSE Observation",
	"Construct RFI", "Construct Submittal", "Construct NCR", "Construct Snag", "Construct Valuation",
	"Construct Subcontract", "Construct Sub Valuation", "Construct Retention Release",
)
permission_query_conditions = {dt: f"{_perm}.query_conditions" for dt in PROJECT_SCOPED}
has_permission = {dt: f"{_perm}.has_permission" for dt in PROJECT_SCOPED}

_acc = "neotec_construct.utils.accounting"
_prj = "neotec_construct.project_hooks"
_tag = "neotec_construct.utils.tagging"
doc_events = {
	"Project": {
		"validate": f"{_prj}.validate",
		"on_update": f"{_prj}.on_update",
		"on_trash": f"{_prj}.on_trash",
	},
	"Sales Invoice": {
		"on_submit": f"{_acc}.on_invoice_submit",
		"before_cancel": f"{_acc}.before_invoice_cancel",
		"on_cancel": f"{_acc}.on_invoice_cancel",
		"on_trash": f"{_acc}.on_invoice_trash",
	},
	"Purchase Invoice": {
		"validate": f"{_tag}.validate_tags",
		"on_submit": f"{_acc}.on_invoice_submit",
		"before_cancel": f"{_acc}.before_invoice_cancel",
		"on_cancel": f"{_acc}.on_invoice_cancel",
		"on_trash": f"{_acc}.on_invoice_trash",
	},
	"Journal Entry": {
		"validate": f"{_tag}.validate_tags",
		"before_cancel": f"{_acc}.before_journal_cancel",
	},
	"Payment Entry": {
		"on_submit": f"{_acc}.on_payment_change",
		"on_cancel": f"{_acc}.on_payment_change",
	},
	"Material Request": {
		"validate": f"{_tag}.validate_tags",
		"on_submit": f"{_tag}.on_material_request_change",
		"on_cancel": f"{_tag}.on_material_request_change",
	},
	"Purchase Order": {"validate": f"{_tag}.validate_tags"},
	"Purchase Receipt": {"validate": f"{_tag}.validate_tags"},
	"Stock Entry": {"validate": f"{_tag}.validate_tags"},
}

scheduler_events = {
	"daily": [
		"neotec_construct.tasks.refresh_projects",
		"neotec_construct.tasks.update_registers",
		"neotec_construct.tasks.remind_missing_diaries",
		"neotec_construct.tasks.guarantee_alerts",
		"neotec_construct.tasks.rfi_and_submittal_digest",
	],
	"weekly": [
		"neotec_construct.tasks.weekly_project_narratives",
	],
}

jinja = {
	"methods": [
		"neotec_construct.utils.jinja_methods.boq_sections",
		"neotec_construct.utils.jinja_methods.company_block",
		"neotec_construct.utils.jinja_methods.project_block",
		"neotec_construct.utils.jinja_methods.amount_in_words_ar",
		"neotec_construct.utils.jinja_methods.print_logo",
	],
}


