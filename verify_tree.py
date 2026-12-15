#!/usr/bin/env python3
"""Structural guard for Neotec Construct. Run before every push:

    python verify_tree.py

Checks DocType JSON integrity, links, controllers, hooks paths, whitelisted methods
called from JavaScript, reports, print formats, workspace links and translations.
Exits non-zero on any error.
"""

from __future__ import annotations

import ast
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "neotec_construct"
errors, warnings = [], []

EXTERNAL = {
	"Company", "Customer", "Supplier", "Item", "UOM", "Project", "Cost Center", "Account", "Currency", "User", "Asset",
	"Sales Invoice", "Purchase Invoice", "Journal Entry", "Sales Taxes and Charges Template", "Purchase Taxes and Charges Template",
	"DocType", "Material Request", "Item Group",
}
STANDARD = {"name", "owner", "creation", "modified", "modified_by", "docstatus", "idx", "parent", "parentfield", "parenttype",
            "doctype", "flags", "meta", "amended_from", "naming_series"}


def scrub(s):
	return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def err(msg):
	errors.append(msg)


modules = [m.strip() for m in (APP / "modules.txt").read_text().splitlines() if m.strip()]
module_dirs = {scrub(m): m for m in modules}
for m in module_dirs:
	if not (APP / m / "__init__.py").exists():
		err(f"module folder missing __init__.py: {m}")

# ----------------------------------------------------------------- doctypes
doctypes = {}
for js in APP.glob("*/doctype/*/*.json"):
	if js.stem != js.parent.name:
		continue
	try:
		d = json.loads(js.read_text())
	except Exception as e:
		err(f"bad JSON {js}: {e}")
		continue
	if d.get("doctype") != "DocType":
		continue
	name = d["name"]
	doctypes[name] = (d, js)
	if scrub(name) != js.parent.name:
		err(f"{name}: folder {js.parent.name} should be {scrub(name)}")
	mod_dir = js.parent.parent.parent.name
	if module_dirs.get(mod_dir) != d.get("module"):
		err(f"{name}: module '{d.get('module')}' does not match folder {mod_dir}")
	for need in ("__init__.py", f"{js.stem}.py"):
		if not (js.parent / need).exists():
			err(f"{name}: missing {need}")
	names = [f["fieldname"] for f in d["fields"]]
	if len(names) != len(set(names)):
		dup = {n for n in names if names.count(n) > 1}
		err(f"{name}: duplicate fieldnames {dup}")
	if d.get("field_order") != names:
		err(f"{name}: field_order out of step with fields")
	if d.get("is_submittable") and not d.get("istable") and "amended_from" not in names:
		err(f"{name}: submittable without amended_from")
	if d.get("title_field") and d["title_field"] not in names:
		err(f"{name}: title_field {d['title_field']} missing")
	if not d.get("istable") and not d.get("issingle") and not d.get("permissions"):
		err(f"{name}: no permissions")

for name, (d, js) in doctypes.items():
	for f in d["fields"]:
		if f["fieldtype"] in ("Link", "Table", "Table MultiSelect") and f.get("options"):
			opt = f["options"]
			if opt not in doctypes and opt not in EXTERNAL:
				err(f"{name}.{f['fieldname']}: unknown target {opt}")
			if f["fieldtype"] == "Table" and opt in doctypes and not doctypes[opt][0].get("istable"):
				err(f"{name}.{f['fieldname']}: {opt} is not a child table")
		if f.get("fetch_from"):
			src, _, tgt = f["fetch_from"].partition(".")
			link = next((x for x in d["fields"] if x["fieldname"] == src), None)
			if not link:
				err(f"{name}.{f['fieldname']}: fetch_from source {src} missing")
			elif link.get("options") in doctypes:
				tnames = {x["fieldname"] for x in doctypes[link["options"]][0]["fields"]} | STANDARD
				if tgt not in tnames:
					err(f"{name}.{f['fieldname']}: fetch_from {link['options']}.{tgt} missing")

# ----------------------------------------------------------------- controllers
def class_info(py: Path):
	tree = ast.parse(py.read_text())
	classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
	return tree, classes


for name, (d, js) in doctypes.items():
	py = js.parent / f"{js.stem}.py"
	if not py.exists():
		continue
	try:
		tree, classes = class_info(py)
	except SyntaxError as e:
		err(f"{py}: {e}")
		continue
	cls_name = name.replace(" ", "").replace("/", "")
	cls = next((c for c in classes if c.name == cls_name), None)
	if not cls:
		err(f"{name}: class {cls_name} not found in {py.name}")
		continue
	fields = {f["fieldname"] for f in d["fields"]} | STANDARD
	methods = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
	allowed = fields | methods | {"get", "set", "append", "save", "insert", "submit", "cancel", "delete", "reload", "db_set",
	                              "is_new", "has_value_changed", "get_doc_before_save", "as_dict", "update", "run_method",
	                              "check_permission", "add_comment", "get_url", "get_password", "get_formatted", "precision",
	                              "throw", "msgprint"}
	for node in ast.walk(cls):
		if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
			if node.attr.startswith("_") or node.attr in allowed:
				continue
			err(f"{name}: controller uses self.{node.attr}, which is not a field or method")
	# child rows: `for r in self.<table>` -> r.<attr> must be a child field
	tables = {f["fieldname"]: f["options"] for f in d["fields"] if f["fieldtype"] == "Table"}
	def check_scope(target, it, scope):
		if isinstance(it, ast.Attribute) and isinstance(it.value, ast.Name) and it.value.id == "self" and it.attr in tables \
				and isinstance(target, ast.Name) and tables[it.attr] in doctypes:
			var = target.id
			cfields = {f["fieldname"] for f in doctypes[tables[it.attr]][0]["fields"]} | STANDARD | {"get", "set", "as_dict", "db_set", "meta"}
			for sub in ast.walk(scope):
				if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == var and sub.attr not in cfields:
					err(f"{name}: row.{sub.attr} is not a field of {tables[it.attr]}")

	for node in ast.walk(cls):
		if isinstance(node, ast.For):
			check_scope(node.target, node.iter, ast.Module(body=node.body, type_ignores=[]))
		elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
			for g in node.generators:
				check_scope(g.target, g.iter, node)
	# js -> frm.call("method") must be whitelisted
	cjs = js.parent / f"{js.stem}.js"
	if cjs.exists():
		calls = set(re.findall(r"frm\.call\(\s*[\"']([a-z_]+)[\"']", cjs.read_text()))
		calls |= set(re.findall(r"frm\.call\(\{\s*method:\s*[\"']([a-z_]+)[\"']", cjs.read_text()))
		wl = set()
		for n in cls.body:
			if isinstance(n, ast.FunctionDef) and any("whitelist" in ast.unparse(dec) for dec in n.decorator_list):
				wl.add(n.name)
		for c in calls - wl:
			err(f"{name}: JS calls '{c}' which is not a whitelisted controller method")
		# button fields handled by JS
		for f in d["fields"]:
			if f["fieldtype"] == "Button" and f["fieldname"] not in cjs.read_text():
				warnings.append(f"{name}: button {f['fieldname']} has no JS handler")


# ----------------------------------------------------------------- dotted paths
def resolve(path: str) -> bool:
	parts = path.split(".")
	for i in range(len(parts) - 1, 0, -1):
		mod = ROOT.joinpath(*parts[:i])
		file = mod.with_suffix(".py")
		target = parts[i:]
		if file.exists():
			tree = ast.parse(file.read_text())
			if len(target) == 1:
				return any(isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == target[0] for n in tree.body) or \
					any(isinstance(n, ast.Assign) and any(getattr(t, "id", None) == target[0] for t in n.targets) for n in tree.body)
			return False
	return False


hooks_src = (APP / "hooks.py").read_text()
for p in set(re.findall(r"\"(neotec_construct\.[a-z_.]+)\"", hooks_src)):
	if ROOT.joinpath(*p.split(".")).with_suffix(".py").exists():
		continue  # a module prefix such as _acc
	if not resolve(p):
		err(f"hooks.py: {p} does not resolve")
for m in re.finditer(r"f\"\{(_acc|_tag|_perm)\}\.([a-z_]+)\"", hooks_src):
	base = {"_acc": "neotec_construct.utils.accounting", "_tag": "neotec_construct.utils.tagging",
	        "_perm": "neotec_construct.utils.permissions"}[m.group(1)]
	if not resolve(f"{base}.{m.group(2)}"):
		err(f"hooks.py: {base}.{m.group(2)} does not resolve")

# whitelisted module methods called from JS
whitelisted = set()
for py in APP.rglob("*.py"):
	try:
		tree = ast.parse(py.read_text())
	except SyntaxError as e:
		err(f"{py}: {e}")
		continue
	mod = ".".join(py.relative_to(ROOT).with_suffix("").parts)
	for n in tree.body:
		if isinstance(n, ast.FunctionDef) and any("whitelist" in ast.unparse(dec) for dec in n.decorator_list):
			whitelisted.add(f"{mod}.{n.name}")
for jsf in list(APP.rglob("*.js")):
	for m in re.findall(r"[\"'](neotec_construct\.[a-z_.]+)[\"']", jsf.read_text()):
		if m not in whitelisted:
			err(f"{jsf.relative_to(ROOT)}: calls {m}, not whitelisted")

# ----------------------------------------------------------------- reports, prints, workspace
reports = set()
for js in APP.glob("*/report/*/*.json"):
	d = json.loads(js.read_text())
	reports.add(d["name"])
	if scrub(d["name"]) != js.parent.name:
		err(f"report {d['name']}: folder name")
	for ext in (".py", ".js"):
		if not js.with_suffix(ext).exists():
			err(f"report {d['name']}: missing {ext}")
	if d["ref_doctype"] not in doctypes:
		err(f"report {d['name']}: ref_doctype {d['ref_doctype']}")
for js in APP.glob("*/print_format/*/*.json"):
	d = json.loads(js.read_text())
	if d["doc_type"] not in doctypes:
		err(f"print format {d['name']}: unknown doc_type")
for js in APP.glob("*/workspace/*/*.json"):
	d = json.loads(js.read_text())
	for l in d["links"]:
		if l["type"] == "Link":
			ok = l["link_to"] in (reports if l["link_type"] == "Report" else doctypes)
			if not ok:
				err(f"workspace link {l['link_to']} ({l['link_type']}) not found")
	cards = {p.parent.name for p in APP.glob("*/number_card/*/*.json")}
	for c in d["number_cards"]:
		if scrub(c["number_card_name"]) not in cards:
			err(f"workspace number card {c['number_card_name']} missing")
for js in APP.glob("*/number_card/*/*.json"):
	d = json.loads(js.read_text())
	if d["document_type"] not in doctypes:
		err(f"number card {d['name']}: unknown doctype")

# ----------------------------------------------------------------- translations
keys = [r[0] for r in csv.reader((APP / "translations" / "ar.csv").open(encoding="utf-8")) if r]
dups = {k for k in keys if keys.count(k) > 1}
if dups:
	err(f"translations: duplicate keys {dups}")

for w in warnings:
	print("WARN ", w)
for e in errors:
	print("ERROR", e)
print(f"\n{len(doctypes)} doctypes, {len(reports)} reports, {len(whitelisted)} whitelisted module methods — "
      f"{len(errors)} error(s), {len(warnings)} warning(s)")
sys.exit(1 if errors else 0)
