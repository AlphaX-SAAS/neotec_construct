// Neotec Construct - contractor process map (swimlanes, decisions, live project status)

frappe.pages["construct-process-map"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Construct Process Map"), single_column: true });
	wrapper.map = new NCProcessMap(page);
};

frappe.pages["construct-process-map"].on_page_show = function (wrapper) {
	const p = frappe.route_options && frappe.route_options.project;
	if (p && wrapper.map) {
		frappe.route_options = null;
		wrapper.map.field.set_value(p);
	}
};

const NCPM_RULES = {
	"NC-01": "Stages move only along the allowed path (Tendering → Mobilising → Execution → Substantial Completion → Defects Period → Closed). Closing is blocked while snags are open.",
	"NC-02": "Once the BOQ is approved, quantities, rates, units and item numbers are frozen. They change only through an approved Variation.",
	"NC-03": "A Variation is submitted only when the client status is Approved, and never reduces a line below what was executed or valued.",
	"NC-04": "One diary per project, date and shift; no diaries for future dates; plant can only be booked while it is on hire.",
	"NC-05": "Cumulative site progress cannot pass the BOQ quantity unless Construct Settings allow it.",
	"NC-06": "Hire invoices cover each period once; off-hire cannot be earlier than the last diary that used the machine.",
	"NC-07": "Valuations need an approved BOQ, move forward in time, and lump-sum lines cannot be valued above the BOQ quantity.",
	"NC-08": "Retention is capped at the contract limit; advance recovery never makes the amount due negative (the shortfall carries forward).",
	"NC-09": "Valuations are cancelled newest first; a submitted invoice must be cancelled before its valuation.",
	"NC-10": "The retention and deductions journal is posted when the invoice is submitted and reversed automatically when it is cancelled.",
	"NC-11": "Subcontracts warn when a BOQ line is let beyond its quantity or above the client rate.",
	"NC-12": "An NCR backcharge is deducted once, in the subcontractor's next valuation, and is locked afterwards.",
	"NC-13": "Delay notices outside the notice window are flagged; contractor-risk delays carry no extension of time.",
	"NC-14": "Retention released can never exceed the retention held in the General Ledger for that project and party.",
};

const NCPM_LANES = [
	{ icon: "🏛️", label: "Client & Engineer", ar: "المالك والاستشاري", c: "#1d4ed8", bg: "#eff6ff", fill: "#dbeafe" },
	{ icon: "📑", label: "Commercial / QS", ar: "الإدارة التجارية", c: "#0f766e", bg: "#f0fdfa", fill: "#ccfbf1" },
	{ icon: "📊", label: "Project Controls", ar: "التخطيط والتحكم", c: "#7c3aed", bg: "#f5f3ff", fill: "#ede9fe" },
	{ icon: "🏗️", label: "Site Execution", ar: "التنفيذ بالموقع", c: "#c2410c", bg: "#fff7ed", fill: "#ffedd5" },
	{ icon: "🦺", label: "Quality & HSE", ar: "الجودة والسلامة", c: "#a16207", bg: "#fefce8", fill: "#fef9c3" },
	{ icon: "💰", label: "Finance", ar: "المالية", c: "#15803d", bg: "#f0fdf4", fill: "#dcfce7" },
];

// link spec: [label, target] where target is a DocType, "page:<route>" or "report:<name>"
const NCPM_NODES = [
	{ id: "start", lane: 0, row: 1, kind: "start", title: "Tender won / contract awarded" },
	{ id: "s1", lane: 1, row: 2, kind: "step", n: 1, title: "Project set-up", ar: "تأسيس المشروع",
		desc: "Standard ERPNext Project ticked as Construction Contract, template, cost center (NC-01)",
		links: [["Project", "Project"], ["Contract Template", "Construct Contract Template"]] },
	{ id: "s2", lane: 1, row: 3, kind: "step", n: 2, title: "BOQ & rate build-up", ar: "جدول الكميات وتحليل الأسعار",
		desc: "Sections, lines, resources per unit, budget",
		links: [["BOQ", "Construct BOQ"], ["BOQ Line", "Construct BOQ Line"]] },
	{ id: "d1", lane: 2, row: 4, kind: "decision", title: "BOQ\napproved?" },
	{ id: "n1", lane: 1, row: 5, kind: "note", title: "Correct quantities & rates" },
	{ id: "s3", lane: 2, row: 6, kind: "step", n: 3, title: "Mobilisation", ar: "التجهيز",
		desc: "Bonds, team, plant on hire (NC-02 now applies)",
		links: [["Guarantee", "Construct Guarantee"], ["Plant Hire", "Construct Plant Hire"]] },
	{ id: "s4", lane: 1, row: 7, kind: "step", n: 4, title: "Let subcontract packages", ar: "عقود الباطن",
		desc: "Subcontract rates vs client rates (NC-11)",
		links: [["Subcontract", "Construct Subcontract"]] },
	{ id: "s5", lane: 3, row: 8, kind: "step", n: 5, title: "Daily site execution", ar: "اليومية الموقعية",
		desc: "Labour, plant, quantities, photos (NC-04, NC-05, NC-06)",
		links: [["Site Diary", "Construct Site Diary"], ["Plant Hire", "Construct Plant Hire"]] },
	{ id: "s6", lane: 4, row: 9, kind: "step", n: 6, title: "Quality & safety control", ar: "الجودة والسلامة",
		desc: "RFIs, submittals, NCRs, HSE (NC-12)",
		links: [["RFI", "Construct RFI"], ["Submittal", "Construct Submittal"], ["NCR", "Construct NCR"], ["HSE", "Construct HSE Observation"]] },
	{ id: "d2", lane: 0, row: 10, kind: "decision", title: "Change or\ndelay?" },
	{ id: "n2", lane: 1, row: 11, kind: "note", title: "Variation / delay claim (NC-03, NC-13)",
		links: [["Variation", "Construct Variation"], ["Delay Event", "Construct Delay Event"]] },
	{ id: "s7", lane: 1, row: 12, kind: "step", n: 7, title: "Monthly valuation", ar: "المستخلص الشهري",
		desc: "Applied vs certified quantities, retention, advance (NC-07, NC-08)",
		links: [["Valuation", "Construct Valuation"]] },
	{ id: "d3", lane: 0, row: 13, kind: "decision", title: "Engineer\ncertifies?" },
	{ id: "n3", lane: 1, row: 14, kind: "note", title: "Re-measure & agree quantities" },
	{ id: "s8", lane: 5, row: 15, kind: "step", n: 8, title: "Invoice, VAT & retention", ar: "الفوترة والضريبة والمحتجزات",
		desc: "Sales invoice, retention journal, payment (NC-09, NC-10)",
		links: [["Sales Invoice", "Sales Invoice"], ["Payment Entry", "Payment Entry"]] },
	{ id: "s9", lane: 5, row: 16, kind: "step", n: 9, title: "Pay subcontractors", ar: "مستخلصات الباطن",
		desc: "Sub valuations, backcharges, purchase invoices",
		links: [["Sub Valuation", "Construct Sub Valuation"], ["Purchase Invoice", "Purchase Invoice"]] },
	{ id: "s10", lane: 2, row: 17, kind: "step", n: 10, title: "Cost, programme & health review", ar: "مراجعة الأداء",
		desc: "EV, S-curve, cash flow, health score",
		links: [["Cockpit", "page:construct-cockpit"], ["Cost Status", "report:Project Cost Status"], ["Portfolio", "report:Construct Portfolio Health"]] },
	{ id: "s11", lane: 4, row: 18, kind: "step", n: 11, title: "Substantial completion & snagging", ar: "الإنجاز والملاحظات",
		desc: "Snag list, defects period starts (NC-01)",
		links: [["Snag", "Construct Snag"]] },
	{ id: "d4", lane: 0, row: 19, kind: "decision", title: "Snags\ncleared?" },
	{ id: "n4", lane: 4, row: 20, kind: "note", title: "Fix & re-inspect" },
	{ id: "s12", lane: 5, row: 21, kind: "step", n: 12, title: "Retention release & close-out", ar: "الإفراج عن المحتجزات والإغلاق",
		desc: "Client and subcontract retention (NC-14)",
		links: [["Retention Release", "Construct Retention Release"], ["Retention Register", "report:Construct Retention Register"]] },
	{ id: "end", lane: 2, row: 22, kind: "end", title: "Project closed" },
];

const NCPM_EDGES = [
	["start", "s1"], ["s1", "s2"], ["s2", "d1"],
	["d1", "n1", "No"], ["n1", "s2", null, "back"],
	["d1", "s3", "Yes"], ["s3", "s4"], ["s4", "s5"], ["s5", "s6"], ["s6", "d2"],
	["d2", "n2", "Yes"], ["n2", "s5", null, "back"],
	["d2", "s7", "No"], ["s7", "d3"],
	["d3", "n3", "No"], ["n3", "s7", null, "back"],
	["d3", "s8", "Yes"], ["s8", "s9"], ["s9", "s10"], ["s10", "s5", "next month", "back"],
	["s10", "s11", "works complete"], ["s11", "d4"],
	["d4", "n4", "No"], ["n4", "s11", null, "back"],
	["d4", "s12", "Yes"], ["s12", "end"],
];

const NCPM_OUTPUTS = [
	{ lane: 1, title: "Contract", items: [["Construction projects", "Project"], ["Approved BOQ", "Construct BOQ"]] },
	{ lane: 2, title: "Mobilisation", items: [["Bank guarantees", "Construct Guarantee"], ["Subcontracts", "Construct Subcontract"]] },
	{ lane: 3, title: "Site records", items: [["Daily site reports", "Construct Site Diary"], ["Plant utilisation", "report:Construct Plant Utilisation"]] },
	{ lane: 4, title: "Quality & HSE", items: [["RFI / NCR logs", "Construct NCR"], ["HSE statistics", "report:Construct HSE Statistics"]] },
	{ lane: 5, title: "Money", items: [["Valuation certificates", "Construct Valuation"], ["Valuation register", "report:Construct Valuation Register"]] },
	{ lane: 0, title: "Hand-over", items: [["Snag list", "Construct Snag"], ["Retention releases", "Construct Retention Release"]] },
];

function ncpm_href(target, project, create) {
	if (target.startsWith("page:")) return `/app/${target.slice(5)}` + (project ? `?project=${encodeURIComponent(project)}` : "");
	if (target.startsWith("report:")) return `/app/query-report/${encodeURIComponent(target.slice(7))}` + (project ? `?project=${encodeURIComponent(project)}` : "");
	const slug = frappe.router.slug(target);
	if (create) return `/app/${slug}/new`;
	if (target === "Project") return project ? `/app/project/${encodeURIComponent(project)}` : "/app/project?nc_is_construction=1";
	const filter = project && target.startsWith("Construct ") && target !== "Construct Contract Template" ? `?project=${encodeURIComponent(project)}` : "";
	return `/app/${slug}${filter}`;
}

class NCProcessMap {
	constructor(page) {
		this.page = page;
		this.status = {};
		this.field = page.add_field({ fieldname: "project", label: __("Project (optional)"), fieldtype: "Link",
			options: "Project", get_query: () => ({ filters: { nc_is_construction: 1 } }), change: () => this.load() });
		page.set_secondary_action(__("Redraw"), () => this.render());
		page.add_inner_button(__("Cockpit"), () => frappe.set_route("construct-cockpit", { project: this.field.get_value() || undefined }));
		if (neotec_construct.demo_status) {
			neotec_construct.demo_status().then((st) => {
				if (!st || !st.can_use) return;  // pre-sales role only, never on a live site
				page.add_menu_item(__("Load Demo Data"), () => neotec_construct.load_demo());
				page.add_menu_item(__("Remove Demo Data"), () => neotec_construct.remove_demo());
			});
		}
		this.render();
		$(window).off("resize.ncpm").on("resize.ncpm", frappe.utils.debounce(() => this.draw_edges(), 120));
	}

	load() {
		const project = this.field.get_value();
		if (!project) {
			this.status = {};
			return this.render();
		}
		frappe.xcall("neotec_construct.api.process_status", { project }).then((s) => {
			this.status = s || {};
			this.render();
		});
	}

	chip(label, target, project) {
		const create = !target.includes(":");
		const create_link = create ? `<a class="ncpm-add" data-dt="${frappe.utils.escape_html(target)}" title="${__("Create")}">＋</a>` : "";
		return `<span class="ncpm-chip"><a href="${ncpm_href(target, project)}">${frappe.utils.escape_html(__(label))}</a>${create_link}</span>`;
	}

	rules(text) {
		return frappe.utils.escape_html(__(text)).replace(/NC-\d{2}/g, (code) =>
			NCPM_RULES[code] ? `<span class="ncpm-rule" tabindex="0">${code}<span class="ncpm-tip"><b>${code}</b> ${frappe.utils.escape_html(__(NCPM_RULES[code]))}</span></span>` : code);
	}

	node(n) {
		const lane = NCPM_LANES[n.lane], project = this.field.get_value();
		const st = this.status.steps ? this.status.steps[n.id] : null;
		const pos = `grid-column:${n.lane + 1};grid-row:${n.row}`;
		if (n.kind === "start" || n.kind === "end") {
			return `<div class="ncpm-node ncpm-pill ${n.kind}" id="ncpm-${n.id}" style="${pos}">${frappe.utils.escape_html(__(n.title))}</div>`;
		}
		if (n.kind === "decision") {
			return `<div class="ncpm-node ncpm-dwrap" id="ncpm-${n.id}" style="${pos}"><div class="ncpm-diamond" style="border-color:${lane.c};background:${lane.bg}">
				<span style="color:${lane.c}">${frappe.utils.escape_html(__(n.title)).replace(/\n/g, "<br>")}</span></div></div>`;
		}
		const links = (n.links || []).map(([l, t]) => this.chip(l, t, project)).join("");
		const live = st ? `<div class="ncpm-live ${st.state || ""}">${frappe.utils.escape_html(st.info || "")}</div>` : "";
		if (n.kind === "note") {
			return `<div class="ncpm-node ncpm-note" id="ncpm-${n.id}" style="${pos};border-color:${lane.c};color:${lane.c}">
				${this.rules(n.title)}${links ? `<div class="ncpm-links">${links}</div>` : ""}${live}</div>`;
		}
		const state = st ? st.state : "";
		return `<div class="ncpm-node ncpm-step ${state}" id="ncpm-${n.id}" style="${pos};--lane:${lane.c};background:${lane.fill}">
			<div class="ncpm-num" style="background:${lane.c}">${state === "done" ? "✓" : n.n}</div>
			<div class="ncpm-title" style="color:${lane.c}">${frappe.utils.escape_html(__(n.title))}</div>
			<div class="ncpm-ar" dir="rtl">${frappe.utils.escape_html(n.ar || "")}</div>
			<div class="ncpm-desc">${this.rules(n.desc || "")}</div>
			<div class="ncpm-links">${links}</div>${live}</div>`;
	}

	render() {
		const s = this.status, project = this.field.get_value();
		const heads = NCPM_LANES.map((l) => `<div class="ncpm-head" style="background:${l.fill};color:${l.c}">
			<span class="ncpm-icon">${l.icon}</span><b>${frappe.utils.escape_html(__(l.label))}</b><span dir="rtl">${l.ar}</span></div>`).join("");
		const bgs = NCPM_LANES.map((l, i) => `<div class="ncpm-lanebg" style="grid-column:${i + 1};background:${l.bg}"></div>`).join("");
		const outputs = NCPM_OUTPUTS.map((o, i) => {
			const l = NCPM_LANES[o.lane];
			return `<div class="ncpm-out" style="border-color:${l.c}"><div class="ncpm-out-t" style="color:${l.c}"><span style="background:${l.c}">${i + 1}</span>${frappe.utils.escape_html(__(o.title))}</div>
				${o.items.map(([t, target]) => `<a href="${ncpm_href(target, project)}">• ${frappe.utils.escape_html(__(t))}</a>`).join("")}</div>`;
		}).join("");
		const banner = s.project ? `<div class="ncpm-banner"><b>${frappe.utils.escape_html(s.project.title)}</b>
			<span class="ncpm-badge">${__(s.project.stage)}</span>
			<span>${__("Progress")} ${flt(s.project.pct_complete).toFixed(1)}% / ${__("Planned")} ${flt(s.project.pct_planned).toFixed(1)}%</span>
			${s.project.health_band ? `<span class="ncpm-badge h-${s.project.health_band.replace(/ /g, "-")}">${__(s.project.health_band)} ${Math.round(s.project.health_score || 0)}</span>` : ""}
			<span class="text-muted">${__("Green = done · amber = where the project is now · grey = not reached")}</span></div>` : "";
		$(this.page.body).html(`<div class="ncpm-wrap">
			<div class="ncpm-header"><div class="ncpm-h1">${__("Contractor Project Process Flow")}</div>
				<div class="ncpm-h1 ar" dir="rtl">مسار مشروع المقاولات</div>
				<div class="text-muted small">${__("From contract award to retention release. Click a step to open the list, ＋ to create. Hover NC codes for the rule the system enforces.")}</div>
				<div class="ncpm-brand">Neotec Construct</div></div>
			${banner}
			<div class="ncpm-heads">${heads}</div>
			<div class="ncpm-grid" id="ncpm-grid">${bgs}
				<svg class="ncpm-svg" id="ncpm-svg"><defs><marker id="ncpm-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
					<path d="M0 0L10 5L0 10z" fill="#475569"/></marker></defs></svg>
				${NCPM_NODES.map((n) => this.node(n)).join("")}</div>
			<div class="ncpm-outs-h">${__("Key outputs")}</div><div class="ncpm-outs">${outputs}</div>
			<div class="text-muted small" style="margin-top:10px">${__("Your contracts may add steps (for example authority inspections); the order above is the typical KSA contractor cycle.")}</div>
		</div>`);
		$(this.page.body).find(".ncpm-add").on("click", (e) => {
			const dt = $(e.currentTarget).attr("data-dt");
			const p = this.field.get_value();
			if (dt === "Project") return frappe.new_doc("Project", { nc_is_construction: 1, project_type: "Construction" });
			const meta_has_project = dt.startsWith("Construct ") && !["Construct Contract Template", "Construct Sub Valuation"].includes(dt);
			frappe.new_doc(dt, p && meta_has_project ? { project: p } : {});
		});
		setTimeout(() => this.draw_edges(), 50);
	}

	draw_edges() {
		const grid = document.getElementById("ncpm-grid"), svg = document.getElementById("ncpm-svg");
		if (!grid || !svg) return;
		svg.querySelectorAll("path.e, text.l").forEach((x) => x.remove());
		const g = grid.getBoundingClientRect();
		svg.setAttribute("viewBox", `0 0 ${g.width} ${g.height}`);
		const box = (id) => {
			const el = document.getElementById(`ncpm-${id}`);
			const inner = el && (el.querySelector(".ncpm-diamond") || el);
			if (!inner) return null;
			const r = inner.getBoundingClientRect(); // already the rotated bounds for diamonds
			return { x: r.left - g.left, y: r.top - g.top, w: r.width, h: r.height,
				cx: r.left - g.left + r.width / 2, cy: r.top - g.top + r.height / 2, decision: inner.classList.contains("ncpm-diamond") };
		};
		const exits = {};
		const add = (d, dashed, colour) => {
			const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
			p.setAttribute("d", d); p.setAttribute("class", "e");
			p.setAttribute("fill", "none"); p.setAttribute("stroke", colour || "#475569"); p.setAttribute("stroke-width", "1.6");
			if (dashed) p.setAttribute("stroke-dasharray", "5 4");
			p.setAttribute("marker-end", "url(#ncpm-arrow)");
			svg.appendChild(p);
		};
		const label = (x, y, t) => {
			const tx = document.createElementNS("http://www.w3.org/2000/svg", "text");
			tx.setAttribute("x", x); tx.setAttribute("y", y); tx.setAttribute("class", "l"); tx.textContent = __(t);
			svg.appendChild(tx);
		};
		NCPM_EDGES.forEach(([from, to, text, kind]) => {
			const a = box(from), b = box(to);
			if (!a || !b) return;
			if (kind === "back") {
				const right = Math.max(a.x + a.w, b.x + b.w) + 14;
				const left_side = b.cx < a.cx;
				if (left_side) {
					const x = Math.min(a.x, b.x) - 14;
					add(`M${a.x},${a.cy} H${x} V${b.cy} H${b.x}`, true, "#94a3b8");
					if (text) label(x + 4, (a.cy + b.cy) / 2, text);
				} else {
					add(`M${a.x + a.w},${a.cy} H${right} V${b.cy} H${b.x + b.w}`, true, "#94a3b8");
					if (text) label(right + 4, (a.cy + b.cy) / 2, text);
				}
				return;
			}
			const sy = a.y + a.h, ty = b.y;
			if (a.decision && Math.abs(a.cx - b.cx) >= 4 && !exits[from]) {
				// first exit of a decision to another lane leaves from the side facing the target
				exits[from] = 1;
				const sx = b.cx > a.cx ? a.x + a.w : a.x;
				add(`M${sx},${a.cy} H${b.cx} V${ty}`);
				if (text) label((sx + b.cx) / 2 - 8, a.cy - 6, text);
				return;
			}
			if (Math.abs(a.cx - b.cx) < 4) {
				add(`M${a.cx},${sy} V${ty}`);
				if (text) label(a.cx + 6, (sy + ty) / 2, text);
			} else {
				const my = sy + Math.max((ty - sy) / 2, 8);
				add(`M${a.cx},${sy} V${my} H${b.cx} V${ty}`);
				if (text) label((a.cx + b.cx) / 2 - 10, my - 4, text);
			}
		});
	}
}
