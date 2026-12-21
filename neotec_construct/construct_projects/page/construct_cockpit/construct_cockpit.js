// Neotec Construct - project cockpit
frappe.pages["construct-cockpit"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Construct Cockpit"), single_column: true });
	wrapper.cockpit = new NCCockpit(page, wrapper);
};

frappe.pages["construct-cockpit"].on_page_show = function (wrapper) {
	const p = frappe.route_options && frappe.route_options.project;
	if (p && wrapper.cockpit) {
		frappe.route_options = null;
		wrapper.cockpit.field.set_value(p);
	}
};

class NCCockpit {
	constructor(page, wrapper) {
		this.page = page;
		this.$body = $(`<div class="nc-cockpit"><div class="text-muted" style="padding:40px;text-align:center">${__("Choose a project")}</div></div>`).appendTo(page.main);
		this.field = page.add_field({ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project",
			get_query: () => ({ filters: { nc_is_construction: 1 } }),
			change: () => this.load() });
		page.set_primary_action(__("Refresh Figures"), () => this.refresh_figures(), "refresh");
		page.add_inner_button(__("Open Project"), () => this.project && frappe.set_route("Form", "Project", this.project));
		page.add_inner_button(__("Weekly Narrative"), () => this.narrative());
		page.add_inner_button(__("Process Map"), () => frappe.set_route("construct-process-map", { project: this.project || undefined }));
		const p = frappe.route_options && frappe.route_options.project;
		if (p) { frappe.route_options = null; this.field.set_value(p); }
	}

	load() {
		this.project = this.field.get_value();
		if (!this.project) return;
		this.$body.html(`<div class="text-muted" style="padding:40px;text-align:center">${__("Loading...")}</div>`);
		Promise.all([
			frappe.xcall("neotec_construct.api.cockpit", { project: this.project }),
			frappe.xcall("neotec_construct.api.s_curve", { project: this.project }),
			frappe.xcall("neotec_construct.api.cashflow", { project: this.project }),
		]).then(([data, curve, cash]) => this.render(data, curve, cash));
	}

	refresh_figures() {
		if (!this.project) return;
		frappe.call({ method: "neotec_construct.project_hooks.refresh_figures", args: { project: this.project }, freeze: true })
			.then(() => this.load());
	}

	narrative() {
		if (!this.project) return;
		frappe.call({ method: "neotec_construct.ai.project_narrative", args: { project: this.project }, freeze: true }).then((r) =>
			frappe.msgprint({ title: __("Weekly Narrative"), wide: true, message: `<div style="white-space:pre-wrap">${frappe.utils.escape_html(r.message || "")}</div>` }));
	}

	render(d, curve, cash) {
		const p = d.project, cur = p.currency, m = (v) => format_currency(v || 0, cur);
		const kpi = (label, value, sub, cls) => `<div class="nc-kpi ${cls || ""}"><div class="l">${label}</div><div class="v">${value}</div><div class="s">${sub || ""}</div></div>`;
		const idx = (v) => (v ? flt(v).toFixed(2) : "-");
		const band = (p.health_band || "Watch").replace(/ /g, "-");
		const days_left = p.revised_completion_date ? frappe.datetime.get_day_diff(p.revised_completion_date, frappe.datetime.get_today()) : null;
		const c = d.counts, s = d.safety;
		const list = (rows, fn) => rows.length ? `<ul class="nc-list">${rows.map(fn).join("")}</ul>` : `<div class="text-muted small">${__("Nothing to show")}</div>`;
		this.$body.html(`
			<div class="nc-hero">
				<div><h3>${frappe.utils.escape_html(p.project_title)}</h3>
					<div class="nc-sub">${frappe.utils.escape_html(p.project_title_ar || "")} · ${__(p.stage)} · ${frappe.utils.escape_html(p.customer || "")}</div>
					<div class="nc-sub">${__("Revised completion")}: ${frappe.datetime.str_to_user(p.revised_completion_date) || "-"}
						${p.extension_days ? `(+${p.extension_days} ${__("days EOT")})` : ""} ${days_left !== null ? `· ${days_left} ${__("days left")}` : ""}</div>
				</div>
				<div class="nc-score"><div class="v">${Math.round(p.health_score || 0)}</div><div class="b nc-band-${band}">${__(p.health_band || "-")}</div></div>
			</div>
			<div class="nc-kpis">
				${kpi(__("Revised Contract"), m(p.revised_value), `${__("Approved VOs")} ${m(p.approved_variations)}`)}
				${kpi(__("Pending VOs"), m(p.pending_variations), `${c.draft_variations} ${__("draft")}`, p.pending_variations > 0 ? "warn" : "")}
				${kpi(__("Progress"), `${flt(p.pct_complete).toFixed(1)}%`, `${__("Planned")} ${flt(p.pct_planned).toFixed(1)}%`, p.pct_complete + 5 < p.pct_planned ? "warn" : "good")}
				${kpi("SPI / CPI", `${idx(p.spi)} / ${idx(p.cpi)}`, __("Schedule / cost performance"), (p.spi < 0.9 || p.cpi < 0.9) ? "bad" : "")}
				${kpi(__("Valued to Date"), m(p.valued_to_date), "")}
				${kpi(__("Actual Cost"), m(p.actual_cost), `${__("Commitments")} ${m(p.committed_cost)}`)}
				${kpi(__("Estimate at Completion"), m(p.eac), `${__("Budget")} ${m(p.budget_cost)}`, p.eac > p.budget_cost ? "warn" : "good")}
				${kpi(__("Safe Man-hours"), format_number(s.safe_man_hours, null, 0), `LTIFR ${s.ltifr} · TRIR ${s.trir}`, s.lti ? "warn" : "good")}
			</div>
			<div class="nc-grid">
				<div>
					<div class="nc-card"><h5>${__("S-Curve: planned vs earned vs actual")}</h5><div class="nc-chart-s"></div></div>
					<div class="nc-card"><h5>${__("Cash-flow forecast (net, cumulative)")}</h5><div class="nc-chart-cash"></div>
						<div class="small text-muted">${cash.length ? `${__("Peak funding need")}: <b>${m(cash[0].peak_funding)}</b>` : ""}</div></div>
					<div class="nc-card"><h5>${__("Sections")}</h5><div class="nc-chart-sec"></div></div>
					<div class="nc-card"><h5>${__("Workforce - last 14 days")}</h5><div class="nc-chart-lab"></div></div>
				</div>
				<div>
					<div class="nc-card"><h5>${__("Health drivers")}</h5>${list((p.health_drivers || "").split("\n").filter(Boolean), (x) => `<li>${frappe.utils.escape_html(x)}</li>`)}</div>
					<div class="nc-card"><h5>${__("Open items")}</h5><ul class="nc-list">
						<li><a href="/app/construct-rfi?project=${encodeURIComponent(p.name)}&status=Open">${__("Open RFIs")}</a><span class="nc-pill">${c.open_rfis} (${c.overdue_rfis} ${__("overdue")})</span></li>
						<li><a href="/app/construct-ncr?project=${encodeURIComponent(p.name)}">${__("Open NCRs")}</a><span class="nc-pill">${c.open_ncrs}</span></li>
						<li><a href="/app/construct-snag?project=${encodeURIComponent(p.name)}">${__("Open snags")}</a><span class="nc-pill">${c.open_snags}</span></li>
						<li><a href="/app/construct-hse-observation?project=${encodeURIComponent(p.name)}">${__("Open HSE actions")}</a><span class="nc-pill">${c.open_hse}</span></li>
						<li><a href="/app/construct-submittal?project=${encodeURIComponent(p.name)}">${__("Submittals under review")}</a><span class="nc-pill">${c.submittals_pending}</span></li>
						<li><span>${__("Procurement at risk")}</span><span class="nc-pill">${c.procurement_risk}</span></li></ul></div>
					<div class="nc-card"><h5>${__("Guarantees")}</h5>${list(d.guarantees, (g) => `<li><a href="/app/construct-guarantee/${g.name}">${__(g.guarantee_type)}</a><span>${m(g.amount)} · ${g.days_to_expiry} ${__("d")}</span></li>`)}</div>
					<div class="nc-card"><h5>${__("Valuations")}</h5>${list(d.valuations, (v) => `<li><a href="/app/construct-valuation/${v.name}">#${v.valuation_no} · ${frappe.datetime.str_to_user(v.period_to)}</a><span>${m(v.due_this)} <span class="nc-pill">${__(v.status)}</span></span></li>`)}</div>
					<div class="nc-card"><h5>${__("Latest photos")}</h5><div class="nc-gallery">${d.photos.map((ph) => `<a class="nc-thumb" href="${ph.image}" target="_blank"><img src="${ph.image}"><span>${frappe.utils.escape_html(ph.caption || ph.diary_date)}</span></a>`).join("") || `<div class="text-muted small">${__("No photos yet")}</div>`}</div></div>
				</div>
			</div>`);
		const short = (s) => frappe.datetime.str_to_obj(s).toLocaleDateString(undefined, { month: "short", year: "2-digit" });
		if (curve.length) {
			new frappe.Chart(this.$body.find(".nc-chart-s")[0], { type: "line", height: 260, colors: ["#b8c4d0", "#1f8a83", "#e8590c"],
				lineOptions: { regionFill: 0, hideDots: 1 }, axisOptions: { xIsSeries: 1 },
				data: { labels: curve.map((r) => short(r.month)), datasets: [
					{ name: __("Planned"), values: curve.map((r) => r.planned_cum) },
					{ name: __("Earned"), values: curve.map((r) => r.earned_cum ?? null) },
					{ name: __("Actual"), values: curve.map((r) => r.actual_cum ?? null) }] } });
		}
		if (cash.length) {
			new frappe.Chart(this.$body.find(".nc-chart-cash")[0], { type: "axis-mixed", height: 220, colors: ["#2f9e44", "#c92a2a", "#0f2a44"],
				data: { labels: cash.map((r) => short(r.month)), datasets: [
					{ name: __("Inflow"), values: cash.map((r) => r.inflow), chartType: "bar" },
					{ name: __("Outflow"), values: cash.map((r) => -r.outflow), chartType: "bar" },
					{ name: __("Cumulative"), values: cash.map((r) => r.cumulative), chartType: "line" }] } });
		}
		if (d.sections.length) {
			new frappe.Chart(this.$body.find(".nc-chart-sec")[0], { type: "bar", height: 220, colors: ["#b8c4d0", "#1f8a83", "#e8a33d"],
				data: { labels: d.sections.map((x) => x.section_code), datasets: [
					{ name: __("Contract"), values: d.sections.map((x) => x.contract) },
					{ name: __("Work done"), values: d.sections.map((x) => x.done) },
					{ name: __("Actual cost"), values: d.sections.map((x) => x.actual) }] } });
		}
		if (d.diaries_last_14.length) {
			new frappe.Chart(this.$body.find(".nc-chart-lab")[0], { type: "bar", height: 200, colors: ["#0f2a44", "#1fb5a9"], barOptions: { stacked: 1 },
				data: { labels: d.diaries_last_14.map((x) => frappe.datetime.str_to_user(x.diary_date)), datasets: [
					{ name: __("Non-Saudi"), values: d.diaries_last_14.map((x) => x.heads - x.saudi) },
					{ name: __("Saudi"), values: d.diaries_last_14.map((x) => x.saudi) }] } });
		}
	}
}
