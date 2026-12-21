"""Neotec Construct demo data.

Creates bilingual masters (UOMs, item groups, materials, customers, subcontractors, plant supplier,
cost and revenue accounts, 15% VAT templates) and two demo projects:

* DEMO-NKV  Al Nakheel Villas Compound - Phase 1   (Execution, ~5 months of history)
* DEMO-RBG  Riyadh Business Gate - Tower B Fit-out (Tendering, draft BOQ)

Every transaction goes through the real controllers, so the demo also proves the rules.
Access: only users with the **Construct Demo Manager** role (not System Manager by default), and only until
the site is locked for go-live. Every record the demo creates is logged in Construct Demo Record, so removal
takes away exactly what the demo added. Lock for Go-Live removes the data, disables the role and blocks the
tools permanently (unlock only from the bench console as Administrator).

Idempotent: masters are matched by name, projects by code (DEMO-...).
"""

from __future__ import annotations

import traceback

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from neotec_construct import project_fields as pf
from neotec_construct.utils import common

P1, P2 = "DEMO-NKV", "DEMO-RBG"

UOMS = [("m³", 0), ("m²", 0), ("m", 0), ("Ton", 0), ("Nos", 1), ("LS", 1), ("Month", 0), ("Day", 0), ("Hour", 0),
        ("L", 0), ("Bag", 1)]

MATERIALS = [
	# code, name, arabic, uom, rate
	("NC-CON-C40", "Ready-mix concrete C40", "خرسانة جاهزة C40", "m³", 285),
	("NC-CON-C20", "Blinding concrete C20", "خرسانة نظافة C20", "m³", 230),
	("NC-REB-16", "Reinforcement steel 16mm", "حديد تسليح 16 مم", "Ton", 2850),
	("NC-PLY-18", "Formwork plywood 18mm", "خشب شدات 18 مم", "m²", 32),
	("NC-BLK-20", "Hollow concrete block 20cm", "بلوك أسمنتي مفرغ 20 سم", "Nos", 3.2),
	("NC-CEM-OPC", "Cement OPC 50kg", "أسمنت بورتلاندي 50 كجم", "Bag", 16),
	("NC-SND-W", "Washed sand", "رمل مغسول", "m³", 45),
	("NC-WPR-4", "Bituminous membrane 4mm", "عزل بيتوميني 4 مم", "m²", 28),
	("NC-TIL-6060", "Porcelain tile 60x60", "بورسلان 60×60", "m²", 55),
	("NC-PNT-EM", "Emulsion paint", "دهان بلاستيك", "L", 14),
	("NC-PVC-110", "uPVC drainage pipe 110mm", "مواسير صرف 110 مم", "m", 22),
	("NC-DSL", "Diesel", "ديزل", "L", 1.66),
]

CUSTOMERS = [
	("Al Nakheel Real Estate Development Co.", "شركة النخيل للتطوير العقاري", "310123456700003"),
	("Riyadh Business Gate Co.", "شركة بوابة الرياض للأعمال", "310987654300003"),
]

SUPPLIERS = [
	("Gulf MEP Contracting Co.", "Subcontractors"),
	("Arabian Waterproofing Est.", "Subcontractors"),
	("Saudi Equipment Rental Co.", "Plant Hire"),
	("Yamama Building Materials", "Building Materials"),
]

TRADE_RATES = {"Mason": 180, "Shuttering Carpenter": 190, "Steel Fixer": 190, "Electrician": 220, "Plumber": 210,
               "Welder": 210, "Painter": 170, "Tiler": 190, "HVAC Technician": 230, "Scaffolder": 160,
               "Equipment Operator": 230, "Helper": 110, "Foreman": 300, "Site Engineer": 650, "Surveyor": 420,
               "Safety Officer": 400}

# section, line_no, description, arabic, uom, qty, rate, start_day, end_day, curve, build-up
# build-up rows: (cost_type, resource, item, uom, qty_per_unit, unit_rate, waste_pct)
NKV_SECTIONS = [("A", "Preliminaries", "الأعمال التمهيدية", "Preliminaries"),
                ("B", "Substructure", "الأعمال تحت الأرض", "Structural"),
                ("C", "Superstructure", "الهيكل الخرساني", "Structural"),
                ("D", "Masonry and Finishes", "المباني والتشطيبات", "Architectural"),
                ("E", "MEP Services", "الأعمال الكهروميكانيكية", "Mechanical"),
                ("F", "External Works", "الأعمال الخارجية", "Infrastructure")]

CONCRETE_BUILDUP = [("Material", "Concrete C40", "NC-CON-C40", "m³", 1.0, 285, 2),
                    ("Material", "Rebar", "NC-REB-16", "Ton", 0.12, 2850, 3),
                    ("Material", "Formwork plywood", "NC-PLY-18", "m²", 0.8, 32, 10),
                    ("Labour", "Steel fixer", None, "Day", 0.35, 190, 0),
                    ("Labour", "Carpenter", None, "Day", 0.40, 190, 0),
                    ("Plant", "Concrete pump", None, "Hour", 0.04, 420, 0)]

NKV_LINES = [
	("A", "A.1", "Site establishment, offices and mobilisation", "تجهيز الموقع والمكاتب والتعبئة", "LS", 1, 350000, 0, 30, "Linear",
	 [("Overhead", "Site offices and welfare", None, "LS", 1, 180000, 0), ("Plant", "Mobilisation of plant", None, "LS", 1, 60000, 0)]),
	("A", "A.2", "Site management and supervision", "الإدارة والإشراف بالموقع", "Month", 14, 85000, 0, 420, "Linear",
	 [("Labour", "Site management team", None, "Month", 1, 62000, 0)]),
	("B", "B.1", "Excavation in all soils including disposal", "الحفر في جميع أنواع التربة مع الترحيل", "m³", 6800, 28, 10, 70, "Linear",
	 [("Plant", "Excavator 20T with tippers", None, "Hour", 0.05, 380, 0), ("Labour", "Helper", None, "Day", 0.02, 110, 0)]),
	("B", "B.2", "Blinding concrete C20, 100mm", "خرسانة نظافة C20 بسماكة 100 مم", "m³", 420, 330, 40, 80, "Linear",
	 [("Material", "Concrete C20", "NC-CON-C20", "m³", 1.0, 230, 3), ("Labour", "Mason", None, "Day", 0.15, 180, 0)]),
	("B", "B.3", "Reinforced concrete C40 to raft and footings", "خرسانة مسلحة C40 للقواعد واللبشة", "m³", 1850, 720, 50, 120, "S",
	 CONCRETE_BUILDUP),
	("B", "B.4", "Bituminous waterproofing to substructure", "عزل بيتوميني للأعمال تحت الأرض", "m²", 5200, 48, 90, 140, "Linear",
	 [("Subcontract", "Waterproofing applicator", None, "m²", 1, 38, 0)]),
	("C", "C.1", "Reinforced concrete C40 columns and walls", "أعمدة وجدران خرسانة مسلحة C40", "m³", 980, 860, 110, 260, "S",
	 CONCRETE_BUILDUP),
	("C", "C.2", "Reinforced concrete C40 slabs and beams", "بلاطات وكمرات خرسانة مسلحة C40", "m³", 2450, 790, 130, 300, "S",
	 CONCRETE_BUILDUP),
	("D", "D.1", "Hollow blockwork 200mm", "مباني بلوك مفرغ 200 مم", "m²", 18500, 68, 220, 330, "Linear",
	 [("Material", "Hollow block", "NC-BLK-20", "Nos", 12.5, 3.2, 5), ("Material", "Cement", "NC-CEM-OPC", "Bag", 0.25, 16, 5),
	  ("Labour", "Mason", None, "Day", 0.12, 180, 0)]),
	("D", "D.2", "Internal cement plaster", "لياسة أسمنتية داخلية", "m²", 36000, 32, 260, 360, "Linear",
	 [("Material", "Cement", "NC-CEM-OPC", "Bag", 0.3, 16, 5), ("Material", "Sand", "NC-SND-W", "m³", 0.025, 45, 10),
	  ("Labour", "Mason", None, "Day", 0.06, 180, 0)]),
	("D", "D.3", "Porcelain floor tiles 60x60 on screed", "بلاط بورسلان 60×60", "m²", 14200, 125, 300, 390, "Linear",
	 [("Material", "Porcelain tile", "NC-TIL-6060", "m²", 1.0, 55, 8), ("Labour", "Tiler", None, "Day", 0.08, 190, 0)]),
	("D", "D.4", "Emulsion paint, three coats", "دهان بلاستيك ثلاث طبقات", "m²", 41000, 22, 330, 410, "Linear",
	 [("Material", "Emulsion paint", "NC-PNT-EM", "L", 0.45, 14, 5), ("Labour", "Painter", None, "Day", 0.02, 170, 0)]),
	("E", "E.1", "uPVC drainage pipework including fittings", "مواسير صرف مع القطع", "m", 9200, 68, 230, 380, "Linear",
	 [("Subcontract", "MEP subcontract - drainage", None, "m", 1, 55, 0)]),
	("E", "E.2", "Electrical power and lighting per villa", "أعمال الكهرباء والإنارة لكل فيلا", "Nos", 48, 72000, 240, 400, "Linear",
	 [("Subcontract", "MEP subcontract - electrical", None, "Nos", 1, 61000, 0)]),
	("E", "E.3", "Split AC units supply and install", "توريد وتركيب وحدات تكييف سبليت", "Nos", 384, 4200, 330, 410, "Linear",
	 [("Subcontract", "MEP subcontract - HVAC", None, "Nos", 1, 3600, 0)]),
	("F", "F.1", "Interlock paving to roads and parking", "رصف انترلوك للطرق والمواقف", "m²", 7800, 95, 360, 420, "Linear",
	 [("Subcontract", "Paving subcontract", None, "m²", 1, 78, 0)]),
]

RBG_LINES = [
	("A", "A.1", "Preliminaries and site set-up", "LS", 1, 180000),
	("B", "B.1", "Gypsum board partitions", "m²", 6400, 115),
	("B", "B.2", "Suspended ceiling 60x60", "m²", 9200, 85),
	("B", "B.3", "Raised access floor", "m²", 7800, 240),
	("C", "C.1", "Lighting and small power", "m²", 9200, 145),
	("C", "C.2", "HVAC modifications and diffusers", "m²", 9200, 120),
]


# =========================================================================== access control
DEMO_ROLE = "Construct Demo Manager"
MASTER_DOCTYPES = ("UOM", "Item Group", "Supplier Group", "Account", "Sales Taxes and Charges Template",
                   "Purchase Taxes and Charges Template", "Item", "Customer", "Supplier", "Address")


def _settings():
	return frappe.get_single("Construct Settings")


def can_use_demo(user: str | None = None) -> bool:
	user = user or frappe.session.user
	if frappe.db.get_single_value("Construct Settings", "demo_locked"):
		return False
	return user == "Administrator" or DEMO_ROLE in frappe.get_roles(user)


def _guard():
	"""Demo tools need the Construct Demo Manager role and an unlocked site. System Manager alone is not enough."""
	if frappe.db.get_single_value("Construct Settings", "demo_locked"):
		frappe.throw(_("Demo tools are locked: this site went live on {0}.").format(
			frappe.utils.format_datetime(frappe.db.get_single_value("Construct Settings", "go_live_on"))),
			frappe.PermissionError, title=_("Live Site"))
	if frappe.session.user != "Administrator" and DEMO_ROLE not in frappe.get_roles():
		frappe.throw(_("Only users with the {0} role can use demo data.").format(frappe.bold(DEMO_ROLE)), frappe.PermissionError)


def _log(doc, kind=None):
	run = frappe.flags.nc_demo_run
	if not run or doc.doctype == "Construct Demo Record":
		return
	kind = kind or ("Master" if doc.doctype in MASTER_DOCTYPES else "Project" if doc.doctype == "Project" else "Transaction")
	frappe.get_doc({"doctype": "Construct Demo Record", "run_id": run, "ref_doctype": doc.doctype, "ref_name": doc.name,
	                "kind": kind, "created_on": frappe.utils.now_datetime()}).insert(ignore_permissions=True)


def _update_counter():
	count = frappe.db.count("Construct Demo Record")
	frappe.db.set_single_value("Construct Settings", "demo_record_count", count)
	return count


@frappe.whitelist()
def demo_status():
	s = _settings()
	return {"can_use": can_use_demo(), "locked": bool(s.demo_locked), "records": frappe.db.count("Construct Demo Record"),
	        "loaded_on": s.demo_loaded_on, "go_live_on": s.go_live_on, "locked_by": s.locked_by,
	        "projects": frappe.get_all("Project", filters={pf.field("project_code"): ("like", "DEMO-%")}, pluck="name")}


# =========================================================================== entry points
@frappe.whitelist()
def load_demo_data():
	_guard()
	frappe.flags.mute_emails = True
	frappe.flags.nc_demo_run = frappe.generate_hash(length=10)
	ctx = frappe._dict(steps=[])
	run = lambda name, fn: _step(ctx, name, fn)  # noqa: E731
	try:
		run("Company and settings", lambda: _company(ctx))
		if not ctx.company:
			return {"steps": ctx.steps}
		run("Units of measure and item groups", _uoms_and_groups)
		run("Accounts (revenue, cost, VAT)", lambda: _accounts(ctx))
		run("VAT 15% templates", lambda: _vat_templates(ctx))
		run("Items (materials and services)", lambda: _items(ctx))
		run("Customers", _customers)
		run("Subcontractors and suppliers", _suppliers)
		run("Labour trade rates", _trade_rates)
		if _demo_project(P1):
			ctx.steps.append({"step": f"Project {P1}", "ok": True, "error": _("already loaded - skipped")})
		else:
			run("Project 1: set-up and BOQ", lambda: _p1_setup(ctx))
			if ctx.p1:
				run("Project 1: approve BOQ and mobilise", lambda: _p1_mobilise(ctx))
				run("Project 1: guarantees", lambda: _p1_guarantees(ctx))
				run("Project 1: plant hire", lambda: _p1_plant(ctx))
				run("Project 1: subcontracts", lambda: _p1_subcontracts(ctx))
				run("Project 1: delay event and variation", lambda: _p1_change(ctx))
				run("Project 1: site diaries", lambda: _p1_diaries(ctx))
				run("Project 1: RFIs, submittals, NCRs, HSE", lambda: _p1_quality(ctx))
				run("Project 1: client advance payment", lambda: _p1_advance(ctx))
				run("Project 1: client valuations and invoices", lambda: _p1_valuations(ctx))
				run("Project 1: subcontract valuation", lambda: _p1_sub_valuation(ctx))
				run("Project 1: plant hire invoice", lambda: _p1_hire_invoice(ctx))
				run("Project 1: refresh figures and health", lambda: _refresh(ctx.p1))
		if _demo_project(P2):
			ctx.steps.append({"step": f"Project {P2}", "ok": True, "error": _("already loaded - skipped")})
		else:
			run("Project 2: tender stage with draft BOQ", lambda: _p2(ctx))
		frappe.db.set_single_value("Construct Settings", "demo_loaded_on", frappe.utils.now_datetime())
		_update_counter()
	finally:
		frappe.flags.nc_demo_run = None
		frappe.flags.mute_emails = False
	return {"steps": ctx.steps, "projects": [p for p in (ctx.p1, ctx.p2) if p]}


@frappe.whitelist()
def remove_demo_data(keep_masters: int = 0):
	"""Cancel and delete the demo projects with everything posted for them, then the logged demo masters."""
	_guard()
	return _remove_all(int(keep_masters or 0))


def _remove_all(keep_masters=0):
	removed, kept = [], []
	frappe.flags.in_construct_cancel = True
	try:
		for project in frappe.get_all("Project", filters={pf.field("project_code"): ("like", "DEMO-%")}, pluck="name"):
			_remove_project(project)
			removed.append(f"Project {project}")
		# anything else the demo created that is still there (newest first), masters last
		kinds = ("Transaction", "Project") if keep_masters else ("Transaction", "Project", "Master")
		if not keep_masters:
			_release_settings_links()
		for kind in kinds:
			for rec in frappe.get_all("Construct Demo Record", filters={"kind": kind}, fields=["name", "ref_doctype", "ref_name"],
			                          order_by="creation desc"):
				if not frappe.db.exists(rec.ref_doctype, rec.ref_name):
					frappe.db.delete("Construct Demo Record", {"name": rec.name})
					continue
				frappe.db.savepoint("nc_demo_rm")
				try:
					if kind == "Master":
						# never forced: a master the customer has started using stays, with the reason reported
						frappe.delete_doc(rec.ref_doctype, rec.ref_name, ignore_permissions=True)
					else:
						_cancel_delete(rec.ref_doctype, rec.ref_name)
					frappe.db.delete("Construct Demo Record", {"name": rec.name})
					removed.append(f"{rec.ref_doctype} {rec.ref_name}")
				except Exception as e:
					frappe.db.rollback(save_point="nc_demo_rm")
					kept.append(f"{rec.ref_doctype} {rec.ref_name}: {str(e)[:120]}")
		if keep_masters:
			frappe.db.delete("Construct Demo Record", {"kind": ("in", ("Transaction", "Project"))})
	finally:
		frappe.flags.in_construct_cancel = False
	_update_counter()
	return {"removed": len(removed), "kept": kept}


def _release_settings_links():
	"""Construct Settings may point at demo tax templates; clear those links so the templates can go."""
	demo = set(frappe.get_all("Construct Demo Record", filters={"kind": "Master"}, pluck="ref_name"))
	for field in ("sales_taxes_template", "purchase_taxes_template"):
		value = frappe.db.get_single_value("Construct Settings", field)
		if value and value in demo:
			frappe.db.set_single_value("Construct Settings", field, None)


@frappe.whitelist()
def lock_for_go_live(remove_data: int = 1, keep_masters: int = 0):
	"""Close the demo tools for good: optionally remove the demo data, disable the demo role and lock the site."""
	_guard()
	result = _remove_all(int(keep_masters or 0)) if int(remove_data or 0) else {"removed": 0, "kept": []}
	left = frappe.get_all("Project", filters={pf.field("project_code"): ("like", "DEMO-%"),
	                                          pf.field("stage"): ("!=", "Cancelled")}, pluck="name")
	if int(remove_data or 0) and left:
		frappe.throw(_("Demo projects are still on the site ({0}); remove them before going live.").format(", ".join(left)))
	frappe.db.delete("Has Role", {"role": DEMO_ROLE})
	if frappe.db.exists("Role", DEMO_ROLE):
		frappe.db.set_value("Role", DEMO_ROLE, "disabled", 1)
	for field, value in (("demo_locked", 1), ("go_live_on", frappe.utils.now_datetime()), ("locked_by", frappe.session.user)):
		frappe.db.set_single_value("Construct Settings", field, value)
	_settings().add_comment("Info", _("Demo tools locked for go-live by {0}. Demo records removed: {1}; kept: {2}.").format(
		frappe.session.user, result["removed"], len(result["kept"])))
	frappe.clear_cache()
	return result


def unlock_demo_tools():
	"""Emergency only, from the server: bench --site <site> execute neotec_construct.demo.unlock_demo_tools"""
	if frappe.session.user != "Administrator":
		frappe.throw(_("Only Administrator can unlock demo tools, from the bench console."), frappe.PermissionError)
	frappe.db.set_single_value("Construct Settings", "demo_locked", 0)
	if frappe.db.exists("Role", DEMO_ROLE):
		frappe.db.set_value("Role", DEMO_ROLE, "disabled", 0)
	_settings().add_comment("Info", _("Demo tools unlocked from the bench console."))
	frappe.db.commit()


# =========================================================================== helpers
def _step(ctx, name, fn):
	frappe.db.savepoint("nc_demo")
	try:
		fn()
		ctx.steps.append({"step": name, "ok": True})
	except Exception as e:
		frappe.db.rollback(save_point="nc_demo")
		frappe.log_error(title=f"Neotec Construct demo: {name}", message=traceback.format_exc())
		ctx.steps.append({"step": name, "ok": False, "error": str(e)[:300]})


def _insert(doc):
	d = frappe.get_doc(doc) if isinstance(doc, dict) else doc
	d.flags.ignore_permissions = True
	d.insert()
	_log(d)
	return d


def _new_project(data: dict):
	"""Create a standard ERPNext Project from logical construction keys."""
	doc = {"doctype": "Project", pf.field("is_construction"): 1, "project_type": "Construction"
	       if frappe.db.exists("Project Type", "Construction") else None}
	for key, value in data.items():
		doc[pf.field(key)] = value
	p = _insert(doc)
	p.reload()
	return p


def _demo_project(code):
	return frappe.db.get_value("Project", {pf.field("project_code"): code}, "name")


def _day(start, n):
	return getdate(add_days(start, n))


# =========================================================================== masters
def _company(ctx):
	company = common.setting("company") or frappe.defaults.get_global_default("company") or \
		frappe.db.get_value("Company", {}, "name")
	if not company:
		frappe.throw(_("Create a Company (complete the ERPNext setup wizard) before loading demo data."))
	ctx.company = company
	ctx.abbr = frappe.get_cached_value("Company", company, "abbr")
	ctx.currency = frappe.get_cached_value("Company", company, "default_currency")
	from neotec_construct.install import create_accounting_defaults
	create_accounting_defaults(company)


def _uoms_and_groups():
	for name, whole in UOMS:
		if not frappe.db.exists("UOM", name):
			_insert({"doctype": "UOM", "uom_name": name, "must_be_whole_number": whole})
	for group in ("Construction Materials", "Construction Services"):
		if not frappe.db.exists("Item Group", group):
			_insert({"doctype": "Item Group", "item_group_name": group, "parent_item_group": "All Item Groups", "is_group": 0})
	for group in ("Subcontractors", "Plant Hire", "Building Materials"):
		if not frappe.db.exists("Supplier Group", group):
			_insert({"doctype": "Supplier Group", "supplier_group_name": group, "parent_supplier_group": "All Supplier Groups"})


def _group_account(company, root_type, prefer_names=()):
	for n in prefer_names:
		name = frappe.db.get_value("Account", {"company": company, "account_name": n, "is_group": 1}, "name")
		if name:
			return name
	return frappe.db.get_value("Account", {"company": company, "root_type": root_type, "is_group": 1}, "name", order_by="lft desc")


def _leaf(company, name, parent, account_type="", tax_rate=0):
	abbr = frappe.get_cached_value("Company", company, "abbr")
	full = f"{name} - {abbr}"
	if not frappe.db.exists("Account", full):
		_insert({"doctype": "Account", "account_name": name, "company": company, "parent_account": parent,
		         "account_type": account_type, "tax_rate": tax_rate, "is_group": 0})
	return full


def _accounts(ctx):
	c = ctx.company
	income = _group_account(c, "Income", ("Direct Income", "Income"))
	expense = _group_account(c, "Expense", ("Direct Expenses", "Stock Expenses", "Expenses"))
	taxes = _group_account(c, "Liability", ("Duties and Taxes",))
	ctx.acc = frappe._dict(
		revenue=_leaf(c, "Contract Revenue", income, "Income Account"),
		materials=_leaf(c, "Construction Materials Cost", expense, "Expense Account"),
		subcontract=_leaf(c, "Subcontract Cost", expense, "Expense Account"),
		plant=_leaf(c, "Plant Hire Cost", expense, "Expense Account"),
		vat_out=_leaf(c, "VAT 15% Output", taxes, "Tax", 15),
		vat_in=_leaf(c, "VAT 15% Input", taxes, "Tax", 15),
	)


def _vat_templates(ctx):
	s = frappe.get_doc("Construct Settings")
	title = "KSA VAT 15% - Construct"
	sales = frappe.db.get_value("Sales Taxes and Charges Template", {"title": title, "company": ctx.company})
	if not sales:
		sales = _insert({"doctype": "Sales Taxes and Charges Template", "title": title, "company": ctx.company, "taxes": [
			{"charge_type": "On Net Total", "account_head": ctx.acc.vat_out, "rate": 15, "description": "VAT 15% / ضريبة القيمة المضافة"}]}).name
	purchase = frappe.db.get_value("Purchase Taxes and Charges Template", {"title": title, "company": ctx.company})
	if not purchase:
		purchase = _insert({"doctype": "Purchase Taxes and Charges Template", "title": title, "company": ctx.company, "taxes": [
			{"charge_type": "On Net Total", "account_head": ctx.acc.vat_in, "rate": 15, "category": "Total",
			 "add_deduct_tax": "Add", "description": "VAT 15% / ضريبة القيمة المضافة"}]}).name
	s.sales_taxes_template = s.sales_taxes_template or sales
	s.purchase_taxes_template = s.purchase_taxes_template or purchase
	s.company = s.company or ctx.company
	s.flags.ignore_permissions = True
	s.save()


def _item_default(code, company, **accounts):
	item = frappe.get_doc("Item", code)
	row = next((d for d in item.item_defaults if d.company == company), None)
	changed = False
	if not row:
		row = item.append("item_defaults", {"company": company})
		changed = True
	for k, v in accounts.items():
		if v and not row.get(k):
			row.set(k, v)
			changed = True
	if changed:
		item.flags.ignore_permissions = True
		item.save()


def _items(ctx):
	for code, name, ar, uom, rate in MATERIALS:
		if not frappe.db.exists("Item", code):
			_insert({"doctype": "Item", "item_code": code, "item_name": name, "description": f"{name}<br>{ar}",
			         "item_group": "Construction Materials", "stock_uom": uom, "is_stock_item": 0, "is_purchase_item": 1,
			         "is_sales_item": 0, "valuation_rate": rate, "standard_rate": 0})
		_item_default(code, ctx.company, expense_account=ctx.acc.materials)
	s = common.settings()
	_item_default(s.works_item, ctx.company, income_account=ctx.acc.revenue)
	_item_default(s.subcontract_item, ctx.company, expense_account=ctx.acc.subcontract)
	_item_default(s.plant_hire_item, ctx.company, expense_account=ctx.acc.plant)


def _customers():
	group = "Commercial" if frappe.db.exists("Customer Group", "Commercial") else \
		frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
	territory = "Saudi Arabia" if frappe.db.exists("Territory", "Saudi Arabia") else \
		frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
	for name, ar, vat in CUSTOMERS:
		if not frappe.db.exists("Customer", name):
			doc = {"doctype": "Customer", "customer_name": name, "customer_type": "Company", "customer_group": group,
			       "territory": territory, "tax_id": vat, "customer_details": ar}
			if frappe.get_meta("Customer").has_field("customer_name_in_arabic"):
				doc["customer_name_in_arabic"] = ar
			_insert(doc)
		_demo_address("Customer", name)


def _demo_address(link_doctype, link_name):
	"""Saudi national address so ZATCA apps accept the demo tax invoices."""
	if frappe.db.exists("Dynamic Link", {"link_doctype": link_doctype, "link_name": link_name, "parenttype": "Address"}):
		return
	doc = {"doctype": "Address", "address_title": link_name, "address_type": "Billing", "address_line1": "King Fahd Road",
	       "address_line2": "Al Olaya District", "city": "Riyadh", "state": "Riyadh Region", "pincode": "12211",
	       "country": "Saudi Arabia" if frappe.db.exists("Country", "Saudi Arabia") else None, "is_primary_address": 1,
	       "links": [{"link_doctype": link_doctype, "link_name": link_name}]}
	meta = frappe.get_meta("Address")
	for f in meta.fields:
		if "building" in f.fieldname and f.fieldtype in ("Data", "Int"):
			doc[f.fieldname] = "7235"
		elif "district" in f.fieldname and f.fieldtype == "Data":
			doc[f.fieldname] = "Al Olaya"
	_insert(doc)


def _suppliers():
	for name, group in SUPPLIERS:
		if not frappe.db.exists("Supplier", name):
			_insert({"doctype": "Supplier", "supplier_name": name, "supplier_group": group, "supplier_type": "Company"})


def _trade_rates():
	for trade, rate in TRADE_RATES.items():
		if frappe.db.exists("Construct Labour Trade", trade):
			frappe.db.set_value("Construct Labour Trade", trade, {"daily_rate": rate,
			                    "ot_hourly_rate": round(rate / 8 * 1.5, 2)}, update_modified=False)


# =========================================================================== project 1
def _p1_setup(ctx):
	start = add_days(nowdate(), -150)
	ctx.p1_start = getdate(start)
	p = _new_project({
		"project_title": "Al Nakheel Villas Compound - Phase 1",
		"project_title_ar": "مجمع فلل النخيل - المرحلة الأولى", "project_code": P1, "company": ctx.company,
		"customer": CUSTOMERS[0][0], "consultant": "Dar Al Riyadh Engineering Consultants", "contract_ref": "NKV/CON/2026/014",
		"contract_template": "FIDIC Red 2017 - Typical", "city": "Riyadh", "site_address": "Al Narjis District, Riyadh",
		"latitude": 24.8566, "longitude": 46.6619, "award_date": add_days(start, -20), "start_date": start,
		"completion_date": add_days(start, 420),
		"team": [{"user": "Administrator", "role_on_project": "Project Manager", "receives_alerts": 0}],
		"milestones": [
			{"milestone": "Substructure complete", "planned_date": add_days(start, 140), "status": "Achieved", "actual_date": add_days(start, 146)},
			{"milestone": "Structure topped out", "planned_date": add_days(start, 300), "status": "Pending"},
			{"milestone": "MEP first fix complete", "planned_date": add_days(start, 360), "status": "Pending"},
			{"milestone": "Substantial completion", "planned_date": add_days(start, 420), "status": "Pending"}],
	})
	ctx.p1 = p.name
	boq = frappe.get_doc("Construct BOQ", p.get(pf.field("boq")))
	boq.set("sections", [{"section_code": c, "section_title": t, "section_title_ar": ar, "discipline": d} for c, t, ar, d in NKV_SECTIONS])
	boq.flags.ignore_permissions = True
	boq.save()
	for sec, no, desc, ar, uom, qty, rate, s, e, curve, build in NKV_LINES:
		line = frappe.get_doc({
			"doctype": "Construct BOQ Line", "boq": boq.name, "section_code": sec, "line_no": no, "description": desc,
			"description_ar": ar, "uom": uom, "qty": qty, "rate": rate, "planned_start": add_days(start, s),
			"planned_end": add_days(start, e), "curve": curve, "overhead_pct": 8, "profit_pct": 7,
			"line_type": "Lump Sum" if uom == "LS" else "Measured",
			"buildup": [{"cost_type": ct, "resource": r, "item": it, "uom": u, "qty_per_unit": q, "unit_rate": ur, "waste_pct": w}
			            for ct, r, it, u, q, ur, w in build]})
		line.flags.skip_rollup = True
		_insert(line)
	from neotec_construct.utils.boq import rollup_boq
	rollup_boq(boq.name)


def _line(ctx, no):
	return frappe.db.get_value("Construct BOQ Line", {"project": ctx.p1, "line_no": no}, "name") or \
		frappe.db.get_value("Construct BOQ Line", {"boq": common.project_value(ctx.p1, "boq"), "line_no": no}, "name")


def _p1_mobilise(ctx):
	from neotec_construct.project_hooks import set_stage
	frappe.get_doc("Construct BOQ", common.project_value(ctx.p1, "boq")).approve()
	set_stage(ctx.p1, "Mobilising", str(ctx.p1_start))
	set_stage(ctx.p1, "Execution", str(add_days(ctx.p1_start, 7)))


def _p1_guarantees(ctx):
	p = common.project_row(ctx.p1)
	value = flt(p.revised_value)
	for gtype, bank, no, amount, issue, expiry in (
			("Performance Bond", "Saudi National Bank", "SNB-PB-2026-88412", value * 0.10, -25, 420 + 365),
			("Advance Payment Guarantee", "Al Rajhi Bank", "ARB-APG-2026-10577", flt(p.advance_amount), -10, 175)):
		_insert({"doctype": "Construct Guarantee", "project": ctx.p1, "guarantee_type": gtype, "direction": "Issued by Us",
		         "bank": bank, "guarantee_no": no, "amount": round(amount, 2), "currency": ctx.currency,
		         "issue_date": add_days(ctx.p1_start, issue), "expiry_date": add_days(ctx.p1_start, expiry),
		         "commission_pct": 1.25, "margin_amount": round(amount * 0.1, 2)})


def _p1_plant(ctx):
	s = ctx.p1_start
	ctx.hires = {}
	for key, plant, plate, basis, rate, on, off, line, extra in (
			("excavator", "Excavator 20T (CAT 320)", "RUH 4471 KSA", "Day", 1400, 8, 75, "B.1", {"mobilisation_charge": 2500, "demobilisation_charge": 2500}),
			("crane", "Tower crane 8T (Potain MC 175)", "TC-07", "Month", 38000, 100, None, "C.2", {"mobilisation_charge": 45000}),
			("pump", "Concrete pump 42m", "RUH 9902 KSA", "Hour", 450, 48, None, "B.3", {"min_hours_per_day": 4})):
		doc = _insert({"doctype": "Construct Plant Hire", "project": ctx.p1, "plant_type": plant, "plate_no": plate,
		               "ownership": "Hired", "supplier": SUPPLIERS[2][0], "boq_line": _line(ctx, line), "basis": basis,
		               "rate": rate, "currency": ctx.currency, "on_hire_date": add_days(s, on),
		               "off_hire_date": add_days(s, off) if off else None, "hours_per_day": 10, **extra})
		doc.submit()
		ctx.hires[key] = doc.name


def _p1_subcontracts(ctx):
	ctx.subs = {}
	for key, supplier, title, rows, start, end in (
			("mep", SUPPLIERS[0][0], "MEP services package", [("E.1", 9200, 55), ("E.2", 48, 61000), ("E.3", 384, 3600)], 220, 410),
			("wp", SUPPLIERS[1][0], "Substructure waterproofing", [("B.4", 5200, 38)], 85, 145)):
		sc = _insert({"doctype": "Construct Subcontract", "project": ctx.p1, "supplier": supplier, "title": title,
		              "start_date": add_days(ctx.p1_start, start), "end_date": add_days(ctx.p1_start, end),
		              "scope": f"<p>{title} as per drawings and specifications.</p>", "retention_pct": 10, "retention_cap_pct": 5,
		              "payment_days": 60, "lines": [{"boq_line": _line(ctx, no), "qty": q, "rate": r} for no, q, r in rows]})
		sc.submit()
		ctx.subs[key] = sc.name


def _p1_change(ctx):
	s = ctx.p1_start
	ev = _insert({"doctype": "Construct Delay Event", "project": ctx.p1, "title": "Late access to plots 31-36 (existing utility lines)",
	              "cause": "Utility Diversions", "event_start": add_days(s, 20), "event_end": add_days(s, 34),
	              "notice_date": add_days(s, 24), "days_claimed": 15, "days_granted": 10, "cost_claimed": 48000,
	              "cost_granted": 0, "status": "Partly Granted", "critical_path": 1,
	              "description": "<p>SEC overhead line and NWC main crossed plots 31-36; diversion completed by the utility on day 34.</p>"})
	ev.submit()
	rfi = _insert({"doctype": "Construct RFI", "project": ctx.p1, "subject": "Sump pits not shown on substructure drawings",
	               "discipline": "Structural", "raised_on": add_days(s, 70), "required_by": add_days(s, 77), "priority": "High",
	               "boq_line": _line(ctx, "B.4"), "question": "<p>Drainage drawings show 12 sump pits; structural drawings do not. Please confirm and detail.</p>",
	               "response": "<p>Provide 12 RC sump pits per detail SK-114 and extend waterproofing to pits.</p>",
	               "responded_on": add_days(s, 79), "status": "Answered", "cost_impact": 1, "time_impact": 1})
	vo = _insert({"doctype": "Construct Variation", "project": ctx.p1, "title": "Sump pits and additional waterproofing",
	              "title_ar": "غرف تجميع وأعمال عزل إضافية", "origin": "RFI Response", "rfi": rfi.name, "client_ref": "EI-009",
	              "instruction_date": add_days(s, 80), "client_status": "Approved", "approval_date": add_days(s, 95),
	              "approved_by_client": "Eng. Faisal Al-Qahtani", "time_extension_days": 7,
	              "justification": "<p>Engineer's instruction EI-009 following RFI response.</p>",
	              "lines": [{"action": "Change Quantity", "boq_line": _line(ctx, "B.4"), "qty_change": 600},
	                        {"action": "New Line", "section_code": "B", "line_no": "B.5", "description": "RC sump pits 1.2 x 1.2 x 1.5m complete",
	                         "uom": "Nos", "qty_change": 12, "rate": 6800, "budget_rate": 5200}]})
	vo.submit()
	_insert({"doctype": "Construct Variation", "project": ctx.p1, "title": "Upgrade lobby flooring to marble (proposal)",
	         "origin": "Client Instruction", "client_status": "Submitted to Client",
	         "lines": [{"action": "Change Quantity", "boq_line": _line(ctx, "D.3"), "qty_change": 450}]})


def _p1_diaries(ctx):
	s, today = ctx.p1_start, getdate(nowdate())
	lines = {r.line_no: r for r in frappe.get_all("Construct BOQ Line", filters={"project": ctx.p1},
	                                              fields=["name", "line_no", "qty", "planned_start", "planned_end", "line_type"])}
	weekend = common.weekend_days()
	done = {k: 0.0 for k in lines}
	weather = ["Clear", "Hot", "Hot", "Dust", "Clear", "Windy", "Extreme Heat", "Clear"]
	day, i = add_days(s, 5), 0
	pace = {"B.1": 1.0, "B.2": 1.0, "B.3": 0.92, "B.4": 0.85, "B.5": 0.8, "C.1": 0.75, "C.2": 0.7, "A.1": 1.0}
	while getdate(day) < today:
		d = getdate(day)
		if d.weekday() in weekend:
			day = add_days(day, 1)
			continue
		k = (d - s).days
		progress = []
		for no, l in lines.items():
			if no not in pace or not l.planned_start:
				continue
			ps, pe = getdate(l.planned_start), getdate(l.planned_end)
			if not (ps <= d <= add_days(pe, 25)):
				continue
			span = max((pe - ps).days, 1)
			q = flt(l.qty) * 4.0 / span * pace[no]
			q = min(q, flt(l.qty) - done[no])
			if q <= 0.01:
				continue
			q = round(q, 2) if l.line_type != "Lump Sum" else 0
			if l.line_type == "Lump Sum":
				if done[no] or k < 28:
					continue
				q = 1
			done[no] += q
			progress.append({"boq_line": l.name, "qty_today": q, "location": f"Plots {1 + (i * 3) % 48}-{4 + (i * 3) % 48}"})
		heads = 40 if k < 60 else 85 if k < 110 else 120
		labour = [
			{"trade": "Foreman", "employer": "Own", "headcount": 3, "saudi_count": 1, "hours": 10},
			{"trade": "Site Engineer", "employer": "Own", "headcount": 4, "saudi_count": 2, "hours": 9},
			{"trade": "Steel Fixer", "employer": "Own", "headcount": heads // 4, "saudi_count": 0, "hours": 10, "ot_hours": 2 if k > 100 else 0,
			 "boq_line": lines["C.2"].name if k > 130 else lines["B.3"].name},
			{"trade": "Shuttering Carpenter", "employer": "Own", "headcount": heads // 4, "saudi_count": 0, "hours": 10},
			{"trade": "Mason", "employer": "Own", "headcount": heads // 8, "saudi_count": 0, "hours": 10},
			{"trade": "Helper", "employer": "Own", "headcount": heads // 3, "saudi_count": 2, "hours": 10},
			{"trade": "Safety Officer", "employer": "Own", "headcount": 1, "saudi_count": 1, "hours": 10},
		]
		if 85 <= k <= 150:
			labour.append({"trade": "Helper", "employer": "Subcontractor", "subcontract": ctx.subs["wp"], "headcount": 8,
			               "saudi_count": 0, "hours": 9, "boq_line": lines["B.4"].name})
		plant = []
		for key, on, off, hrs in (("excavator", 8, 75, 9), ("pump", 48, 400, 5), ("crane", 100, 400, 10)):
			if on <= k <= off:
				plant.append({"plant_hire": ctx.hires[key], "worked_hours": hrs if i % 5 else hrs - 3,
				              "idle_hours": 1 if i % 5 else 3, "breakdown_hours": 2 if key == "pump" and i % 11 == 0 else 0,
				              "fuel_litres": hrs * 18})
		w = weather[i % len(weather)]
		doc = _insert({"doctype": "Construct Site Diary", "project": ctx.p1, "diary_date": d, "shift": "Day",
		               "weather": w, "temp_max": 44 if w in ("Hot", "Extreme Heat") else 36, "temp_min": 27,
		               "wind_kmh": 38 if w in ("Dust", "Windy") else 14, "weather_source": "Demo data",
		               "weather_lost_hours": 2 if w in ("Dust", "Extreme Heat") else 0,
		               "work_summary": f"<p>Works continued on {', '.join(x['boq_line'].split('-')[-1] for x in progress) or 'site preparation'}.</p>",
		               "planned_tomorrow": "Continue as per three-week look-ahead.",
		               "toolbox_talk_topic": ["Working at height", "Heat stress", "Excavation safety", "Lifting operations"][i % 4],
		               "toolbox_attendees": heads, "permits_issued": 2 + i % 3, "near_misses": 1 if i == 9 else 0,
		               "incidents": 0, "labour": labour, "plant": plant, "progress": progress})
		doc.submit()
		i += 1
		day = add_days(day, 4)
	ctx.diary_count = i


def _p1_quality(ctx):
	s = ctx.p1_start
	_insert({"doctype": "Construct RFI", "project": ctx.p1, "subject": "Rebar lap length at column starters",
	         "discipline": "Structural", "raised_on": add_days(s, 128), "required_by": add_days(s, 135), "priority": "Urgent",
	         "boq_line": _line(ctx, "C.1"), "question": "<p>Drawing S-301 note 4 conflicts with spec 03 21 00 on lap length (40d vs 50d).</p>"})
	_insert({"doctype": "Construct RFI", "project": ctx.p1, "subject": "Finished floor level at villa type B entrance",
	         "discipline": "Architectural", "raised_on": add_days(nowdate(), -3), "required_by": add_days(nowdate(), 4),
	         "question": "<p>Confirm FFL +0.45 or +0.60 for type B entrance steps.</p>"})
	_insert({"doctype": "Construct Submittal", "project": ctx.p1, "submittal_type": "Shop Drawing",
	         "title": "Raft reinforcement shop drawings", "spec_section": "03 21 00", "boq_line": _line(ctx, "B.3"),
	         "submitted_on": add_days(s, 30), "required_by": add_days(s, 44), "consultant_code": "A - Approved"})
	_insert({"doctype": "Construct Submittal", "project": ctx.p1, "submittal_type": "Material", "title": "Porcelain tiles 60x60",
	         "spec_section": "09 30 13", "boq_line": _line(ctx, "D.3"), "supplier": SUPPLIERS[3][0],
	         "submitted_on": add_days(nowdate(), -20), "required_by": add_days(nowdate(), -6),
	         "consultant_code": "C - Revise and Resubmit", "review_comments": "Provide slip resistance test (R10) and colour samples.",
	         "needed_on_site": add_days(s, 300), "lead_time_days": 160})
	_insert({"doctype": "Construct Submittal", "project": ctx.p1, "submittal_type": "Method Statement",
	         "title": "Concrete pouring in hot weather", "status": "Submitted", "submitted_on": add_days(nowdate(), -5),
	         "required_by": add_days(nowdate(), 9)})
	_insert({"doctype": "Construct NCR", "project": ctx.p1, "title": "Honeycombing at raft edge, plots 12-14",
	         "raised_on": add_days(s, 96), "responsible": "Own Works", "boq_line": _line(ctx, "B.3"), "location": "Plots 12-14 raft edge",
	         "description": "Honeycombing over approx. 2.5 m² due to formwork leakage.", "disposition": "Repair",
	         "root_cause": "Formwork joints not sealed", "corrective_action": "Hack, bond and repair with approved mortar; seal joints.",
	         "rework_cost": 3800, "status": "Closed"})
	_insert({"doctype": "Construct NCR", "project": ctx.p1, "title": "Membrane laps below 100mm on retaining wall",
	         "raised_on": add_days(s, 128), "responsible": "Subcontractor", "subcontract": ctx.subs["wp"], "boq_line": _line(ctx, "B.4"),
	         "location": "Retaining wall RW-2", "description": "Side laps measured 60-80mm against 100mm specified.",
	         "disposition": "Rework", "corrective_action": "Strip and re-lay affected strips; QA hold point added.",
	         "rework_cost": 6200, "backcharge_amount": 6200, "status": "Action Taken"})
	for cat, sev, loc, desc, status, action in (
			("Near Miss", "High", "Plot 22", "Unsecured rebar bundle slipped from crane sling during lift.", "Closed", "Re-briefed riggers; tag lines mandatory."),
			("Unsafe Condition", "Medium", "Block C access", "Open edge on slab without guard rail.", "Open", ""),
			("Good Practice", "Low", "Batching area", "Shaded rest area and cold water station well maintained.", "Closed", "")):
		_insert({"doctype": "Construct HSE Observation", "project": ctx.p1, "category": cat, "severity": sev, "location": loc,
		         "observed_on": f"{add_days(nowdate(), -12)} 10:30:00", "description": desc, "status": status,
		         "corrective_action": action, "due_date": add_days(nowdate(), 3) if status == "Open" else None})


def _cash_account(company):
	return frappe.get_cached_value("Company", company, "default_bank_account") or \
		frappe.get_cached_value("Company", company, "default_cash_account")


def _p1_advance(ctx):
	p = common.project_row(ctx.p1)
	if not flt(p.advance_amount):
		return
	paid_to = _cash_account(ctx.company)
	if not paid_to:
		frappe.throw(_("Set a default bank or cash account on the company to record the advance."))
	from neotec_construct.utils import accounting
	if accounting.advance_mode() == accounting.ZATCA_MODE:
		# advance tax invoice (VAT on the advance), then the client's payment against it
		name = accounting.make_advance_invoice(ctx.p1, posting_date=str(add_days(ctx.p1_start, 12)))
		inv = frappe.get_doc("Sales Invoice", name)
		if inv.docstatus == 0:
			inv.flags.ignore_permissions = True
			inv.submit()
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
		pe = get_payment_entry("Sales Invoice", inv.name, bank_account=paid_to)
		pe.posting_date = pe.reference_date = add_days(ctx.p1_start, 15)
		pe.reference_no = "ADV-NKV-001"
		pe.flags.ignore_permissions = True
		pe.insert()
		pe.submit()
		return
	debtors = frappe.get_cached_value("Company", ctx.company, "default_receivable_account")
	pe = frappe.get_doc({
		"doctype": "Payment Entry", "payment_type": "Receive", "company": ctx.company, "posting_date": add_days(ctx.p1_start, 15),
		"party_type": "Customer", "party": p.customer, "paid_from": debtors, "paid_to": paid_to,
		"paid_amount": flt(p.advance_amount), "received_amount": flt(p.advance_amount), "source_exchange_rate": 1,
		"target_exchange_rate": 1, "reference_no": "ADV-NKV-001", "reference_date": add_days(ctx.p1_start, 15),
		"project": p.name, "cost_center": p.cost_center, "remarks": "Mobilisation advance - Neotec Construct demo"})
	pe.set_missing_values()
	pe.flags.ignore_permissions = True
	pe.insert()
	pe.submit()


def _cum_by_date(project, upto):
	return {r[0]: flt(r[1]) for r in frappe.db.sql("""select p.boq_line, sum(p.qty_today) from `tabConstruct Diary Progress` p
		join `tabConstruct Site Diary` d on d.name = p.parent
		where d.docstatus = 1 and d.project = %s and d.diary_date <= %s group by p.boq_line""", (project, upto))}


def _p1_valuations(ctx):
	s = ctx.p1_start
	ctx.vals = []
	prev = {}
	for n, (period_end, mos) in enumerate(((60, 85000), (120, 140000)), start=1):
		upto = _day(s, period_end)
		cum = _cum_by_date(ctx.p1, upto)
		v = frappe.new_doc("Construct Valuation")
		v.project, v.period_to, v.valuation_date = ctx.p1, upto, _day(s, period_end + 4)
		v.materials_on_site = mos
		v.applied_on, v.certifier, v.certificate_ref = _day(s, period_end + 2), "Eng. Faisal Al-Qahtani", f"IPC-{n:02d}"
		for line, qty in sorted(cum.items()):
			# the engineer trims 2% of this period's quantity on the second certificate
			certified = qty if n == 1 else round(max(prev.get(line, 0), qty - (qty - prev.get(line, 0)) * 0.02), 2)
			v.append("lines", {"boq_line": line, "applied_qty": qty, "certified_qty": certified})
		prev = {r.boq_line: flt(r.certified_qty) for r in v.lines}
		v = _insert(v)
		v.submit()
		ctx.vals.append(v.name)
	first = frappe.get_doc("Construct Valuation", ctx.vals[0])
	if first.sales_invoice and frappe.db.get_value("Sales Invoice", first.sales_invoice, "docstatus") == 0:
		si = frappe.get_doc("Sales Invoice", first.sales_invoice)
		si.flags.ignore_permissions = True
		si.submit()  # retention journal and advance-recovery credit note follow through the hooks
		for cn in frappe.get_all("Sales Invoice", filters={"construct_valuation": first.name, "docstatus": 0}, pluck="name"):
			note = frappe.get_doc("Sales Invoice", cn)
			note.flags.ignore_permissions = True
			note.submit()  # submitting the credit note posts the set-off against the valuation invoice
		si.reload()
		paid_to = _cash_account(ctx.company)
		if paid_to:
			from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
			pe = get_payment_entry("Sales Invoice", si.name, bank_account=paid_to)
			pe.posting_date = _day(s, 118)
			pe.reference_no, pe.reference_date = "TRF-NKV-IPC01", _day(s, 118)
			pe.paid_amount = pe.received_amount = round(flt(si.outstanding_amount) * 0.6, 2)
			for ref in pe.references:
				ref.allocated_amount = pe.paid_amount
			pe.flags.ignore_permissions = True
			pe.insert()
			pe.submit()


def _p1_sub_valuation(ctx):
	sv = frappe.new_doc("Construct Sub Valuation")
	sv.subcontract = ctx.subs["wp"]
	sv.period_to = _day(ctx.p1_start, 140)
	sv.valuation_date = _day(ctx.p1_start, 143)
	sv.include_backcharges = 1
	sv.fetch_items()
	cum = _cum_by_date(ctx.p1, sv.period_to)
	for r in sv.lines:
		r.cum_qty = min(cum.get(r.boq_line, 0), flt(frappe.db.get_value("Construct Subcontract Line", r.subcontract_row, "qty")))
	sv = _insert(sv)
	sv.submit()


def _p1_hire_invoice(ctx):
	hire = frappe.get_doc("Construct Plant Hire", ctx.hires["excavator"])
	hire.make_invoice(str(hire.off_hire_date))


def _refresh(project):
	from neotec_construct.utils.costing import refresh_project
	refresh_project(project)


# =========================================================================== project 2
def _p2(ctx):
	start = add_days(nowdate(), 30)
	p = _new_project({
		"project_title": "Riyadh Business Gate - Tower B Office Fit-out",
		"project_title_ar": "بوابة الرياض للأعمال - تجهيز مكاتب البرج ب", "project_code": P2, "company": ctx.company,
		"customer": CUSTOMERS[1][0], "consultant": "Omrania", "contract_template": "Private Lump Sum - Typical",
		"city": "Riyadh", "latitude": 24.7608, "longitude": 46.6386, "start_date": start, "completion_date": add_days(start, 240),
		"team": [{"user": "Administrator", "role_on_project": "Project Manager", "receives_alerts": 0}]})
	ctx.p2 = p.name
	boq = frappe.get_doc("Construct BOQ", p.get(pf.field("boq")))
	boq.set("sections", [{"section_code": "A", "section_title": "Preliminaries", "discipline": "Preliminaries"},
	                     {"section_code": "B", "section_title": "Interior Fit-out", "discipline": "Architectural"},
	                     {"section_code": "C", "section_title": "MEP Modifications", "discipline": "Electrical"}])
	boq.flags.ignore_permissions = True
	boq.save()
	for sec, no, desc, uom, qty, rate in RBG_LINES:
		line = frappe.get_doc({"doctype": "Construct BOQ Line", "boq": boq.name, "section_code": sec, "line_no": no,
		                       "description": desc, "uom": uom, "qty": qty, "rate": rate, "budget_rate": round(rate * 0.82, 2),
		                       "line_type": "Lump Sum" if uom == "LS" else "Measured",
		                       "planned_start": start, "planned_end": add_days(start, 230)})
		line.flags.skip_rollup = True
		_insert(line)
	from neotec_construct.utils.boq import rollup_boq
	rollup_boq(boq.name)
	_insert({"doctype": "Construct Guarantee", "project": p.name, "guarantee_type": "Bid Bond", "direction": "Issued by Us",
	         "bank": "Riyad Bank", "guarantee_no": "RB-BB-2026-3391", "amount": 95000, "currency": ctx.currency,
	         "issue_date": add_days(nowdate(), -20), "expiry_date": add_days(nowdate(), 70), "commission_pct": 1.0})


# =========================================================================== removal
def _cancel_delete(doctype, name):
	if not frappe.db.exists(doctype, name):
		return
	doc = frappe.get_doc(doctype, name)
	doc.flags.ignore_permissions = True
	if doc.docstatus == 1:
		doc.cancel()
	frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)


def _remove_project(project):
	p = frappe.get_doc("Project", project)
	invoices = [("Sales Invoice", n) for n in frappe.get_all("Construct Valuation", filters={"project": project}, pluck="sales_invoice") if n]
	subs = frappe.get_all("Construct Subcontract", filters={"project": project}, pluck="name")
	invoices += [("Purchase Invoice", n) for n in frappe.get_all("Construct Sub Valuation", filters={"subcontract": ("in", subs or [""])},
	                                                             pluck="purchase_invoice") if n]
	hires = frappe.get_all("Construct Plant Hire", filters={"project": project}, pluck="name")
	invoices += [("Purchase Invoice", r.purchase_invoice) for r in frappe.get_all(
		"Construct Plant Hire Billing", filters={"parent": ("in", hires or [""])}, fields=["purchase_invoice"]) if r.purchase_invoice]
	# payments against those invoices, and advances on the ERPNext project
	pes = set()
	for dt, name in invoices:
		pes |= set(frappe.get_all("Payment Entry Reference", filters={"reference_doctype": dt, "reference_name": name}, pluck="parent"))
	pes |= set(frappe.get_all("Payment Entry", filters={"project": project}, pluck="name"))
	for pe in pes:
		_cancel_delete("Payment Entry", pe)
	for dt, name in invoices:
		_cancel_delete(dt, name)
	ordered = [("Construct Retention Release", "posting_date desc"), ("Construct Sub Valuation", "period_to desc"),
	           ("Construct Valuation", "period_to desc"), ("Construct Site Diary", "diary_date desc"),
	           ("Construct Plant Hire", "creation desc"), ("Construct Variation", "vo_no desc"), ("Construct Delay Event", "creation desc"),
	           ("Construct NCR", "creation desc"), ("Construct Subcontract", "creation desc"), ("Construct RFI", "creation desc"),
	           ("Construct Submittal", "revision desc"), ("Construct HSE Observation", "creation desc"), ("Construct Snag", "creation desc"),
	           ("Construct Guarantee", "creation desc")]
	for dt, order in ordered:
		field = "subcontract" if dt == "Construct Sub Valuation" else "project"
		values = (subs or [""]) if dt == "Construct Sub Valuation" else None
		filters = {field: ("in", values)} if values is not None else {field: project}
		for name in frappe.get_all(dt, filters=filters, pluck="name", order_by=order):
			_cancel_delete(dt, name)
	for prefix in [project, *subs]:
		for je in frappe.get_all("Journal Entry", filters={"construct_source_name": ("like", f"{prefix}%")}, pluck="name"):
			_cancel_delete("Journal Entry", je)
	cost_center = p.cost_center
	try:
		frappe.delete_doc("Project", project, ignore_permissions=True)  # the hook removes its BOQ
	except Exception:
		# cancelled ledger entries can still point at it: keep the shell, marked cancelled
		frappe.log_error(title=f"Neotec Construct demo: project {project} kept (linked records)")
		common.set_project(project, {"stage": "Cancelled", "status": "Cancelled", "project_code": f"{p.get(pf.field('project_code'))}-REMOVED"})
		return
	if cost_center and frappe.db.exists("Cost Center", cost_center):
		try:
			frappe.delete_doc("Cost Center", cost_center, ignore_permissions=True)
		except Exception:
			frappe.log_error(title=f"Neotec Construct demo: could not delete Cost Center {cost_center}")
