// The note at the top of the TaxJar tab when a document's tax was derived from
// its Sales Order with no TaxJar call (issue #37, derived_tax.py).

import { beforeEach, describe, expect, it } from "vitest";

import { install_desk, load_taxjar_utils, make_frm } from "./helpers/desk.js";

let taxjar;

beforeEach(() => {
	install_desk();
	taxjar = load_taxjar_utils();
});

function open_form(doc = {}) {
	return make_frm({ doctype: "Delivery Note", fields: ["taxjar_derived_from_html"], doc });
}

function note(frm) {
	return frm.fields_dict.taxjar_derived_from_html.$wrapper;
}

describe("the derived-from note", () => {
	it("names the Sales Order in a blue outline alert", () => {
		const frm = open_form({ taxjar_derived_from: "SAL-ORD-2026-00025" });
		taxjar.render_derived_from(frm);

		const alert = note(frm).find(".es-alert");
		expect(alert.find(".es-alert__title").text()).toBe(
			"Tax reused & calculated from Sales Order: SAL-ORD-2026-00025"
		);
		// Information, not a warning: blue brings the info icon, outline drops the fill.
		expect(alert.attr("data-theme")).toBe("blue");
		expect(alert.attr("data-variant")).toBe("outline");
	});

	it("links each Sales Order to its form", () => {
		const frm = open_form({ taxjar_derived_from: "SAL-ORD-1, SAL-ORD-2" });
		taxjar.render_derived_from(frm);

		const title = note(frm).find(".es-alert__title");
		expect(title.text()).toBe("Tax reused & calculated from Sales Orders: SAL-ORD-1, SAL-ORD-2");
		const links = title.find("a").map((_, a) => $(a).attr("href")).get();
		expect(links).toEqual(["/app/sales-order/SAL-ORD-1", "/app/sales-order/SAL-ORD-2"]);
	});

	it("underlines the link only on hover", () => {
		const frm = open_form({ taxjar_derived_from: "SAL-ORD-1" });
		taxjar.render_derived_from(frm);

		expect(note(frm).find(".taxjar-derived-from a").length).toBe(1);
		const css = document.getElementById("taxjar-derived-from-styles").textContent;
		expect(css).toContain(".taxjar-derived-from a { text-decoration: none; }");
		expect(css).toContain(".taxjar-derived-from a:hover { text-decoration: underline; }");
	});

	it("escapes the order name", () => {
		const frm = open_form({ taxjar_derived_from: "<b>SO</b>" });
		taxjar.render_derived_from(frm);

		expect(note(frm).find(".es-alert__title b").length).toBe(0);
		expect(note(frm).find(".es-alert__title a").text()).toBe("<b>SO</b>");
	});

	it("is empty when TaxJar answered the document itself", () => {
		const frm = open_form({ taxjar_derived_from: "" });
		taxjar.render_derived_from(frm);

		expect(note(frm).html()).toBe("");
	});

	it("clears an old note after the tax is asked again", () => {
		const frm = open_form({ taxjar_derived_from: "SAL-ORD-2026-00025" });
		taxjar.render_derived_from(frm);
		frm.doc.taxjar_derived_from = "";
		taxjar.render_derived_from(frm);

		expect(note(frm).html()).toBe("");
	});

	it("does nothing on a form without the field", () => {
		const frm = make_frm({ doctype: "Delivery Note", doc: { taxjar_derived_from: "SAL-ORD-1" } });
		expect(() => taxjar.render_derived_from(frm)).not.toThrow();
	});
});
