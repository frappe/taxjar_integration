// Sales tax calculated by an integration (issue #38). The form says who
// calculated the tax, and shows none of the TaxJar dialogs, cards and messages
// that do not apply to an imported sale.

import { beforeEach, describe, expect, it, vi } from "vitest";

import {
	answer_scope,
	answer_xcall,
	flush,
	install_desk,
	load_taxjar_utils,
	make_frm,
	message_html,
	message_text,
	record_dialogs,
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
		expect(taxjar.tax_handling(frm).platform).toBe("External Integration");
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
			
		});
		taxjar.ITEMS_CHANGED_DELAY = 0;
		taxjar.imported_item_events().qty(frm);
		await new Promise((resolve) => setTimeout(resolve, 5));
		expect(message_text(frm)).toBe(
			"Some values changed after this transaction was imported from Shopify, and the tax is not updated. Changing an imported transaction is not recommended. Reset Changes →"
		);
		expect(frm.layout.message.find(".taxjar-apply-rate").length).toBe(0);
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
			"Shopify calculated the tax for this order, but additional items (Gift Wrap) were added in ERPNext. Please keep only the Shopify items to ensure accurate tax values."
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
		expect(message_text(frm)).toBe(
			"This transaction looks imported from an external integration that did not set its Tax Handling, which leads to double taxation. Please go through the documentation to fix this. Refer Docs →"
		);
		const $link = frm.layout.message.find(".form-message a");
		expect($link.attr("href")).toBe(
			"https://regional.frappe.io/usa/sales-tax/marketplace-sales/tax-computation#unmarked-imported-sales"
		);
		expect($link.attr("target")).toBe("_blank");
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
		const frm = imported(CE, { doctype: "Sales Order", doc: { taxjar_tax_handling_platform: "Shiprocket" } });
		taxjar.render_status_cards(frm);
		const $avatar = card(frm).find(".taxjar-handling-half").first().find(".es-avatar");
		expect($avatar.find("img").length).toBe(0);
		expect($avatar.text()).toBe("S");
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
		expect(help(CE, "")).toContain("calculated by External Integration");
	});

	function mixed(groups) {
		const frm = imported(CE, { onload: { conflict: "items", conflict_detail: { groups } } });
		taxjar.render_status_cards(frm);
		return { frm, $w: frm.fields_dict.taxjar_status_html.$wrapper };
	}
	const ORDER = { doctype: "Sales Order", name: "SAL-ORD-1", value: CE, platform: "Shopify", rows: ["r1"], items: ["Widget"] };
	const ADDED = { doctype: null, name: null, value: "", platform: "", rows: ["r2"], items: ["Gift Wrap"] };

	it("lists the groups of a mixed draft, with one button that keeps the imported items", () => {
		taxjar.remove_groups = vi.fn();
		const { frm, $w } = mixed([ORDER, ADDED]);
		expect($w.find(".taxjar-keep-group").length).toBe(0);
		expect($w.find("thead th").length).toBe(3);
		expect($w.text()).toContain("Added in ERPNext");
		expect($w.text()).toContain("Gift Wrap");

		const opts = frappe.ui.button.mock.calls.at(-1)[0];
		expect(opts.label).toBe("Keep Shopify Items");
		expect($w.text()).toContain("Keep only the Shopify items");
		expect($w.find(".taxjar-handling-conflict-action button").length).toBe(1);
		opts.onclick();
		expect(taxjar.remove_groups).toHaveBeenCalledWith(frm, expect.anything(), [1]);
	});

	const AMAZON = { doctype: "Sales Order", name: "SAL-ORD-3", value: CFE, platform: "Amazon", rows: ["r4"], items: ["Lamp"] };

	it("lets the user choose the items to keep for orders from two systems, and saves without a submit", () => {
		taxjar.show_split_dialog = vi.fn();
		const { frm, $w } = mixed([ORDER, AMAZON]);
		expect($w.text()).toContain("Bill the orders of each system on their own invoice. Choose the items to keep on this one.");
		const opts = frappe.ui.button.mock.calls.at(-1)[0];
		expect(opts.label).toBe("Choose Items to Keep");
		opts.onclick();
		expect(taxjar.show_split_dialog).toHaveBeenCalledWith(frm, expect.anything(), { submit: false });
	});

	it("names a platform that the integration did not send External Integration", () => {
		mixed([{ ...ORDER, platform: "" }, ADDED]);
		expect(frappe.ui.button.mock.calls.at(-1)[0].label).toBe("Keep External Integration Items");
	});

	it("saves and does not submit when the dialog opens from the card", () => {
		taxjar.remove_groups = vi.fn();
		const dialogs = record_dialogs();
		const frm = imported(CE);
		const summary = { conflict: "orders", conflict_detail: { groups: [ORDER, AMAZON] } };
		taxjar.show_split_dialog(frm, summary, { submit: false });
		expect(dialogs[0].options.primary_action_label).toBe("Keep & Save");
		dialogs[0].options.primary_action();
		expect(taxjar.remove_groups).toHaveBeenCalledWith(frm, summary, [1], false);
	});

	it("recommends keeping both orders when they share one system", () => {
		taxjar.remove_groups = vi.fn();
		const { frm } = mixed([ORDER, { ...ORDER, name: "SAL-ORD-2", rows: ["r3"] }, ADDED]);
		const opts = frappe.ui.button.mock.calls.at(-1)[0];
		expect(opts.label).toBe("Keep Shopify Items");
		opts.onclick();
		expect(taxjar.remove_groups).toHaveBeenCalledWith(frm, expect.anything(), [2]);
	});

	it("checks the imported items in the submit dialog, and keeps the groups the user checks", () => {
		taxjar.remove_groups = vi.fn();
		const dialogs = record_dialogs();
		const frm = imported(CE);
		const summary = { conflict: "items", conflict_detail: { groups: [ORDER, ADDED] } };
		taxjar.show_split_dialog(frm, summary);
		const { options } = dialogs[0];
		expect(options.title).toBe("Choose Items to Keep");
		expect(options.primary_action_label).toBe("Keep & Submit");
		const $html = $("<div>").html(options.fields[0].options);
		expect($html.find('input[type="checkbox"]').length).toBe(2);
		expect($html.find('input[value="0"]').prop("checked")).toBe(true);
		expect($html.find('input[value="1"]').prop("checked")).toBe(false);
		expect($html.find('tr[data-group="0"]').text()).toContain("Recommended");

		options.primary_action();
		expect(taxjar.remove_groups).toHaveBeenCalledWith(frm, summary, [1], true);
	});

	it("checks the groups of the first system when three systems mix", () => {
		const dialogs = record_dialogs();
		const summary = { conflict: "orders", conflict_detail: { groups: [ORDER, AMAZON, ADDED] } };
		taxjar.show_split_dialog(imported(CE), summary);
		const $html = $("<div>").html(dialogs[0].options.fields[0].options);
		expect($html.text()).toContain("Please keep the orders of one system");
		expect($html.find("input:checked").map((_i, box) => box.value).get()).toEqual(["0"]);
		expect($html.text()).not.toContain("Recommended");
	});

	it("refuses to keep nothing, or tax from two systems", () => {
		const summary = { conflict_detail: { groups: [ORDER, AMAZON, ADDED] } };
		expect(taxjar._keeps_one_source(summary, [0])).toBe(true);
		expect(taxjar._keeps_one_source(summary, [0, 1])).toBe(false);
		expect(taxjar._keeps_one_source(summary, [])).toBe(false);

		taxjar.remove_groups = vi.fn();
		const dialogs = record_dialogs();
		taxjar.show_split_dialog(imported(CE), { conflict: "orders", ...summary });
		const d = dialogs[0];
		d.$wrapper.html(d.options.fields[0].options);
		d.$wrapper.find('input[value="1"]').prop("checked", true).trigger("change");
		d.options.primary_action();
		expect(taxjar.remove_groups).not.toHaveBeenCalled();
		expect(frappe.show_alert).toHaveBeenCalled();
	});

	it("removes only the rows of the chosen groups", async () => {
		const frm = imported(CE, { doc: { items: [
			{ doctype: "Sales Invoice Item", name: "r1" },
			{ doctype: "Sales Invoice Item", name: "r2" },
			{ doctype: "Sales Invoice Item", name: "r4" },
		] } });
		const removed = [];
		const row = (name) => ({ remove: () => removed.push(name) });
		frm.get_field = () => ({ grid: { grid_rows_by_docname: { r1: row("r1"), r2: row("r2"), r4: row("r4") } } });
		frm.save = vi.fn(() => Promise.resolve());
		await taxjar.remove_groups(frm, { conflict_detail: { groups: [ORDER, AMAZON, ADDED] } }, [1, 2], true);
		expect(removed).toEqual(["r2", "r4"]);
		expect(frm.save).toHaveBeenNthCalledWith(2, "Submit");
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

describe("an imported credit note that waits for its original", () => {
	function hover_button(error) {
		const frm = imported(CE, {
			doctype: "Sales Invoice",
			doc: { docstatus: 1, is_return: 1, return_against: "SINV-1", taxjar_sync_status: "Queued", taxjar_sync_error: error },
		});
		taxjar.sync_info_body = vi.fn((text, action) => action);
		taxjar._render_taxjar_sync_status_pill(frm);
		const [, options] = frappe.ui.hover_card.mock.calls.at(-1);
		return options.content();
	}

	it("opens the original when the original failed to sync", () => {
		const action = hover_button(
			"The original transaction SINV-1 failed to sync with TaxJar, once it is synced the credit note will automatically sync."
		);
		expect(action).toEqual({ label: "Open Original Invoice", href: "/app/sales-invoice/SINV-1" });
	});

	it("opens the original when the original is still queued", () => {
		expect(
			hover_button("The original transaction SINV-1 is not synced with TaxJar yet, once it is synced the credit note will automatically sync.")
		).toEqual({ label: "Open Original Invoice", href: "/app/sales-invoice/SINV-1" });
	});
});

describe("a held filing", () => {
	it("links to the record that fixes it", () => {
		expect(taxjar.held_filing_action('"Amazon Tax - FI" has no Account Type, so TaxJar does not know what this charge is.')).toEqual({
			label: "Open Account",
			href: "/app/account/Amazon%20Tax%20-%20FI",
		});
		expect(taxjar.held_filing_action('The address "Buyer-Shipping" has no Country, State or ZIP Code that TaxJar can file to.').label).toBe("Open Address");
		expect(taxjar.held_filing_action("TaxJar rejected the request")).toBeNull();
	});

	it("opens the address dialogs when the invoice has no address", () => {
		const frm = make_frm({ doctype: "Sales Invoice", doc: { customer: "CUST-1" } });
		const several = "This invoice has no address, please select one of the addresses of Buyer.";
		const none = "This invoice has no address, please add an address to Buyer.";
		expect(taxjar.held_filing_action(several, frm.doc, frm).label).toBe("Select Address");
		expect(taxjar.held_filing_action(none, frm.doc, frm).label).toBe("Add Address");
		expect(typeof taxjar.held_filing_action(none, frm.doc, frm).onclick).toBe("function");
	});

	it("cancels and amends the invoice with the address the user picks", async () => {
		const frm = make_frm({ doctype: "Sales Invoice", doc: { name: "SINV-1", customer: "CUST-1" } });
		const amend = vi.fn(() => "SINV-1-1");
		answer_xcall(frappe, {
			"taxjar_integration.taxjar_integration.taxjar_integration.get_customer_addresses": [
				{ name: "A1", address_line1: "1 Main St" },
				{ name: "A2", address_line1: "2 Side St" },
			],
			"taxjar_integration.taxjar_integration.taxjar_integration.amend_with_address": amend,
		});
		frappe.confirm = vi.fn((message, yes) => yes());
		frappe.set_route = vi.fn();
		const dialogs = record_dialogs();
		await taxjar.amend_with_address(frm);
		expect(dialogs[0].options.title).toBe("Select Address");

		await dialogs[0].options.primary_action();
		expect(frappe.confirm.mock.calls[0][0]).toContain("This cancels SINV-1");
		expect(amend).toHaveBeenCalledWith({ invoice_name: "SINV-1", address_name: "A1" });
		expect(frappe.set_route).toHaveBeenCalledWith("Form", "Sales Invoice", "SINV-1-1");
	});
});

describe("the save of an imported draft whose items changed", () => {
	function changed_draft() {
		const frm = imported(CE);
		frm._taxjar_imported_items_changed = true;
		frm.reload_doc = vi.fn(() => Promise.resolve());
		frappe.validated = true;
		return frm;
	}

	it("says the change is not recommended, and saves when the user continues", async () => {
		const dialogs = record_dialogs();
		const frm = changed_draft();
		const done = taxjar.confirm_imported_items_changed(frm);
		const { options } = dialogs[0];
		expect(options.title).toBe("Changes Not Recommended");
		expect(options.fields[0].options).toContain("Changing an imported transaction is not recommended.");
		expect([options.primary_action_label, options.secondary_action_label]).toEqual(["Reset Changes", "Continue"]);
		options.secondary_action();
		await done;
		expect(frappe.validated).toBe(true);
		expect(frm.reload_doc).not.toHaveBeenCalled();
	});

	it("stops the save and resets the draft when the user asks", async () => {
		const dialogs = record_dialogs();
		const frm = changed_draft();
		const done = taxjar.confirm_imported_items_changed(frm);
		dialogs[0].options.primary_action();
		await done;
		expect(frappe.validated).toBe(false);
		expect(frm.reload_doc).toHaveBeenCalled();
		expect(frm._taxjar_imported_items_changed).toBe(false);
	});

	it("does not ask when no items changed", async () => {
		const dialogs = record_dialogs();
		const frm = changed_draft();
		frm._taxjar_imported_items_changed = false;
		await taxjar.confirm_imported_items_changed(frm);
		expect(dialogs.length).toBe(0);
	});
});

describe("the platform logo", () => {
	it("shows the logo of a known platform, and a plain badge otherwise", () => {
		expect(taxjar.platform_badge_html("Shopify")).toContain("<svg");
		expect(taxjar.platform_badge_html("Shopify")).toContain('fill="#7AB55C"');
		expect(taxjar.platform_badge_html("TikTok Shop")).toContain('fill="currentColor"');
		expect(taxjar.platform_badge_html("Unicommerce")).toContain('viewBox="5 -52 188 188"');
		expect(taxjar.platform_badge_html("Unicommerce")).toContain('fill="#7EB636"');
		expect(taxjar.platform_badge_html("Shiprocket")).not.toContain("<svg");
		// TaxJar uses the app's own logo, the one in the sidebar.
		expect(taxjar.platform_badge_html("TaxJar")).toContain(`<img src="${taxjar.LOGO_URL}"`);
		expect(taxjar.platform_badge_html("<b>X</b>")).not.toContain("<b>X</b>");
	});

	it("draws the Amazon a in squid ink, or white in the dark theme, with the orange smile", () => {
		const fills = () =>
			taxjar.platform_logo_parts(taxjar.platform_logo("Amazon")).map((part) => part.fill);
		const root = document.documentElement;
		try {
			root.setAttribute("data-theme", "light");
			expect(fills()).toEqual(["#161D26", "#FF6200"]);
			root.setAttribute("data-theme", "dark");
			expect(fills()).toEqual(["#FFFFFF", "#FF6200"]);
		} finally {
			root.removeAttribute("data-theme");
		}
	});

	it("draws a black mark in black, or white in the dark theme, in the avatar image", () => {
		const avatar = () => decodeURIComponent(taxjar.platform_avatar_html("TikTok Shop"));
		const root = document.documentElement;
		try {
			expect(avatar()).toContain('fill="#000000"');
			root.setAttribute("data-theme", "dark");
			expect(avatar()).toContain('fill="#FFFFFF"');
		} finally {
			root.removeAttribute("data-theme");
		}
	});
});
