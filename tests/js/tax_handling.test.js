// Sales tax calculated by an integration (issue #38). The form says who
// calculated the tax, and shows none of the TaxJar dialogs, cards and messages
// that do not apply to an imported sale.

import { beforeEach, describe, expect, it, vi } from "vitest";

import {
	answer_scope,
	flush,
	install_desk,
	load_taxjar_utils,
	make_frm,
	message_html,
	message_text,
	sidebar_section,
	US_CALC,
	US_FILE,
} from "./helpers/desk.js";

const CE = "Calculated Elsewhere, Filed by ERPNext";
const CFE = "Calculated and Filed Elsewhere";

let taxjar;

beforeEach(() => {
	install_desk();
	taxjar = load_taxjar_utils();
});

function imported(value = CE, { doc = {}, onload = {}, ...rest } = {}) {
	return make_frm({
		doc: {
			taxjar_tax_handling: value,
			taxjar_tax_handling_platform: value === CFE ? "Amazon" : "Shopify",
			__onload: { taxjar_tax_handling: onload },
			...doc,
		},
		fields: [
			"taxjar_tab",
			"taxjar_exemption_section",
			"taxjar_breakdown_section",
			"taxjar_status_html",
			"taxjar_sync_status",
		],
		...rest,
	});
}

describe("the reader", () => {
	it("knows both values, and an empty one", () => {
		expect(taxjar.tax_handling(imported(CE))).toMatchObject({ external: true, files_to_taxjar: true });
		expect(taxjar.tax_handling(imported(CFE))).toMatchObject({ external: true, filed_elsewhere: true });
		expect(taxjar.tax_handling(make_frm())).toMatchObject({ external: false });
	});

	it("names an unnamed platform in plain words", () => {
		const frm = imported(CE, { doc: { taxjar_tax_handling_platform: "  " } });
		expect(taxjar.tax_handling(frm).platform).toBe("an external system");
	});
});

describe("the message strip", () => {
	it("says who calculated the tax, in a neutral strip", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CE);
		await taxjar.show_no_address_tax_message(frm);
		expect(message_text(frm)).toBe("Sales tax was calculated by Shopify.");
		expect(frm.layout.message.find(".form-message").hasClass("blue")).toBe(true);
	});

	it("keeps the strip short on a delivery note", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CFE, { doctype: "Delivery Note", onload: { parents: ["SAL-ORD-1"] } });
		await taxjar.show_no_address_tax_message(frm);
		// Kept short: the order link is on the TaxJar tab card.
		expect(message_text(frm)).toBe("Sales tax was calculated and filed by Amazon.");
	});

	it("never says an address is missing or a nexus is not configured", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CE, { doc: { taxjar_nexus_reason: "No nexus in TX", taxjar_has_nexus: 0 } });
		await taxjar.show_no_address_tax_message(frm);
		expect(message_text(frm)).not.toMatch(/address|nexus/i);
	});

	it("shows on a company that files but does not calculate", async () => {
		answer_scope(frappe, US_FILE);
		const frm = imported(CE, { company: US_FILE.company });
		await taxjar.show_no_address_tax_message(frm);
		expect(message_text(frm)).toBe("Sales tax was calculated by Shopify.");
	});

	it("warns when items change on an imported draft", async () => {
		answer_scope(frappe, US_CALC);
		// Imported: 8.88 on $100. Now three of them: $300.
		const frm = imported(CE, {
			doc: { net_total: 300, currency: "USD" },
			onload: { imported_tax: 8.88, imported_net_total: 100, tax_rows: { t1: 8.88 } },
		});
		taxjar.ITEMS_CHANGED_DELAY = 0;
		taxjar.imported_item_events().qty(frm);
		await new Promise((resolve) => setTimeout(resolve, 5));
		expect(message_text(frm)).toContain("The tax is still USD 8.88.");
		expect(message_text(frm)).toContain("At the rate Shopify charged (8.88%), the new items need USD 26.64.");
		expect(frm.layout.message.find(".taxjar-apply-rate").text()).toContain("Set Tax to USD 26.64");
		expect(frm.layout.message.find(".form-message").hasClass("yellow")).toBe(true);
		taxjar.reset_imported_item_changes(frm);
		await taxjar.show_no_address_tax_message(frm);
		expect(message_text(frm)).toBe("Sales tax was calculated by Shopify.");
	});

	it("says a mixed draft cannot be submitted, and why", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CE, {
			onload: {
				conflict: "items",
				conflict_detail: {
					groups: [
						{ doctype: "Sales Order", name: "SAL-ORD-1", value: CE, platform: "Shopify", rows: ["r1"], items: ["Widget"] },
						{ doctype: null, name: null, value: "", platform: "", rows: ["r2"], items: ["Gift Wrap"] },
					],
				},
			},
		});
		await taxjar.show_no_address_tax_message(frm);
		// One line, and a link to the details on the TaxJar tab.
		expect(message_text(frm)).toContain(
			"Gift Wrap was added by hand to this Shopify order, so its tax is not from Shopify. Bill it on its own invoice before you submit."
		);
		expect(frm.layout.message.find(".taxjar-open-handling").length).toBe(1);
	});

	it("escapes the platform name", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CE, { doc: { taxjar_tax_handling_platform: "<b>Shop</b>" } });
		await taxjar.show_no_address_tax_message(frm);
		expect(message_html(frm)).not.toContain("<b>Shop</b>");
	});
});

describe("the safety net", () => {
	it("states the double tax on a document that looks imported", async () => {
		answer_scope(frappe, US_CALC, {
			"taxjar_integration.taxjar_integration.taxjar_integration.check_export_destination": null,
		});
		const frm = make_frm({
			doctype: "Sales Order",
			doc: {
				__onload: { taxjar_tax_handling: { looks_imported: true, double_tax: { taxjar: 8.93, imported: 8.25 } } },
			},
		});
		await taxjar.show_no_address_tax_message(frm);
		expect(message_text(frm)).toContain("looks imported");
		expect(message_text(frm)).toContain("Ask a System Manager to set its Tax Handling.");
		expect(frm.layout.message.find(".form-message").hasClass("orange")).toBe(true);
	});
});

describe("the TaxJar tab", () => {
	// Design 2c: one card, two halves - who calculated, who files.
	function card(frm) {
		return frm.fields_dict.taxjar_status_html.$wrapper;
	}

	it("shows who calculated and who files, in two halves", () => {
		const frm = imported(CE, { doctype: "Sales Order" });
		taxjar.render_status_cards(frm);
		const $c = card(frm);
		expect($c.find(".taxjar-handling-half").length).toBe(2);
		const text = $c.text().replace(/\s+/g, " ");
		expect(text).toContain("Tax Handling");
		expect(text).toContain("Calculated By Shopify");
		expect(text).toContain("Filed By ERPNext");
		expect(card(frm).find(".taxjar-handling-via").text()).toBe("via TaxJar");
		// Frappe's avatar, with the Shopify logo as its image.
		const src = $c.find(".taxjar-handling-half").first().find(".es-avatar img").attr("src");
		expect(decodeURIComponent(src)).toContain('fill="#7AB55C"');
		expect(text).not.toContain("nexus");
	});

	it("puts the order link under Calculated By on a Delivery Note", () => {
		const frm = imported(CE, { doctype: "Delivery Note", onload: { parents: ["SAL-ORD-1"] } });
		taxjar.render_status_cards(frm);
		const $from = card(frm).find(".taxjar-handling-half").first().find(".taxjar-handling-sub a");
		expect($from.attr("href")).toBe("/app/sales-order/SAL-ORD-1");
	});

	it("names the platform under both halves when the platform files it", () => {
		const frm = imported(CFE, { doctype: "Sales Order" });
		taxjar.render_status_cards(frm);
		const text = card(frm).text().replace(/\s+/g, " ");
		expect(text).toContain("Calculated By Amazon");
		expect(text).toContain("Filed By Amazon");
		expect(text).not.toContain("via TaxJar");
	});

	it("lets the avatar show the first letter of a platform with no logo", () => {
		const frm = imported(CE, { doctype: "Sales Order", doc: { taxjar_tax_handling_platform: "Unicommerce" } });
		taxjar.render_status_cards(frm);
		const $avatar = card(frm).find(".taxjar-handling-half").first().find(".es-avatar");
		expect($avatar.find("img").length).toBe(0);
		expect($avatar.text()).toBe("U");
	});

	it("explains itself through Frappe's icon button and its tooltip", () => {
		const frm = imported(CE, { doctype: "Sales Order" });
		taxjar.render_status_cards(frm);
		const opts = frappe.ui.button.mock.calls.at(-1)[0];
		expect(opts).toMatchObject({ icon: "info", variant: "ghost" });
		expect(card(frm).find(".taxjar-handling-head button.es-button").length).toBe(1);
	});

	it("names the platform in the tooltip, for each tax handling value", () => {
		const help = (value, platform) =>
			taxjar.render_status_cards(imported(value, { doctype: "Sales Order", doc: { taxjar_tax_handling_platform: platform } })) ||
			frappe.ui.button.mock.calls.at(-1)[0].tooltip.text;
		expect(help(CE, "Shopify")).toBe(
			"The sales tax for this transaction is calculated by Shopify, and ERPNext syncs it to TaxJar."
		);
		expect(help(CFE, "Amazon")).toBe(
			"Amazon calculates the sales tax for this transaction and files it. ERPNext does not sync it to TaxJar."
		);
		expect(help(CE, "")).toContain("calculated by an external system");
	});

	it("lists the groups of a mixed draft, each with a button that keeps it", () => {
		const frm = imported(CE, {
			onload: {
				conflict: "items",
				conflict_detail: {
					groups: [
						{ doctype: "Sales Order", name: "SAL-ORD-1", value: CE, platform: "Shopify", rows: ["r1"], items: ["Widget"] },
						{ doctype: null, name: null, value: "", platform: "", rows: ["r2"], items: ["Gift Wrap"] },
					],
				},
			},
		});
		taxjar.render_status_cards(frm);
		const $w = frm.fields_dict.taxjar_status_html.$wrapper;
		expect($w.find(".taxjar-keep-group").length).toBe(2);
		expect($w.text()).toContain("Added by hand");
		expect($w.text()).toContain("Gift Wrap");
	});

	it("hides the TaxJar breakdown of an imported sale", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CE);
		await taxjar.toggle_taxjar_ui(frm);
		expect(frm.fields_dict.taxjar_breakdown_section.df.hidden).toBe(1);
		expect(frm.fields_dict.taxjar_tab.df.hidden).toBe(0);
	});
});

describe("no TaxJar dialog for an imported sale", () => {
	it("skips the extra-charges dialog, the address checks and the return prompt", async () => {
		answer_scope(frappe, US_CALC);
		const frm = imported(CE, { doc: { is_return: 1 } });
		await taxjar.confirm_foreign_tax_rows(frm);
		await taxjar.check_shipping_address(frm);
		await taxjar.check_destination_address(frm);
		await taxjar.prompt_for_return_reference(frm);
		await flush();
		const methods = frappe.xcall.mock.calls.map(([method]) => method);
		expect(methods.some((m) => m.endsWith("preview_foreign_tax_rows"))).toBe(false);
		expect(methods.some((m) => m.endsWith("get_destination_address"))).toBe(false);
	});
});

describe("the sidebar pill", () => {
	it("shows Excluded from the draft on for a sale filed elsewhere", async () => {
		answer_scope(frappe, US_FILE);
		const frm = imported(CFE, { company: US_FILE.company });
		taxjar.render_sync_status_sidebar_pill(frm);
		await flush();
		expect(sidebar_section().text()).toContain("Excluded");
		expect(sidebar_section().text()).not.toContain("Submit to Sync");
	});

	it("explains the reason with the platform", () => {
		expect(taxjar.exclusion_reason_text("Calculated and Filed Elsewhere", false, "Amazon")).toBe(
			"Sales tax was calculated and filed by Amazon, so this invoice is not sent to TaxJar."
		);
		expect(taxjar.exclusion_reason_text("Calculated and Filed Elsewhere")).toContain("not sent to TaxJar");
	});
});

describe("a held filing", () => {
	it("links to the record that fixes it", () => {
		expect(taxjar.held_filing_action('"Amazon Tax - FI" has no Account Type, so TaxJar cannot tell tax from a fee.')).toEqual({
			label: "Open Account",
			href: "/app/account/Amazon%20Tax%20-%20FI",
		});
		expect(taxjar.held_filing_action('The address "Buyer-Shipping" has no Country, State or ZIP Code that TaxJar can file to.').label).toBe("Open Address");
		expect(taxjar.held_filing_action("No address to file to. X", { customer: "CUST-1" }).href).toBe("/app/customer/CUST-1");
		expect(taxjar.held_filing_action("TaxJar rejected the request")).toBeNull();
	});
});

describe("the tax at the imported rate", () => {
	it("scales each imported tax row to the new net total", async () => {
		const frm = imported(CE, {
			doc: {
				net_total: 300,
				taxes: [
					{ doctype: "Sales Taxes and Charges", name: "t1", tax_amount: 4.0 },
					{ doctype: "Sales Taxes and Charges", name: "t2", tax_amount: 4.88 },
					{ doctype: "Sales Taxes and Charges", name: "ship", tax_amount: 10 },
				],
			},
		});
		const summary = { imported_net_total: 100, tax_rows: { t1: 4.0, t2: 4.88 } };
		frappe.model.set_value = vi.fn(() => Promise.resolve());
		await taxjar.apply_imported_rate(frm, summary);
		const calls = frappe.model.set_value.mock.calls.map(([, name, , value]) => [name, value]);
		// Shipping is not tax, and does not grow with the items.
		expect(calls).toEqual([["t1", 12.0], ["t2", 14.64]]);
	});
});

describe("the platform logo", () => {
	it("shows the logo of a known platform, and a plain badge otherwise", () => {
		expect(taxjar.platform_badge_html("Shopify")).toContain("<svg");
		expect(taxjar.platform_badge_html("Shopify")).toContain('fill="#7AB55C"');
		expect(taxjar.platform_badge_html("TikTok Shop")).toContain('fill="currentColor"');
		expect(taxjar.platform_badge_html("Unicommerce")).not.toContain("<svg");
		// TaxJar uses the app's own logo, the one in the sidebar.
		expect(taxjar.platform_badge_html("TaxJar")).toContain(`<img src="${taxjar.LOGO_URL}"`);
		expect(taxjar.platform_badge_html("<b>X</b>")).not.toContain("<b>X</b>");
	});
});
