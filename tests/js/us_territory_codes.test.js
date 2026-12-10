// United States territories and military post offices (issue #36).
//
// A United States address can carry a territory code (PR, GU, ...) or a
// military code (AA, AE, AP). Shopify and other channels send them for real
// orders. The State Code (US) box offered only the fifty states and DC, so such
// an address could not be saved with a correct code.
//
// Every address picker offers the longer list. The exemption pickers and the
// company's own address in the guided setup keep the fifty states and DC.

import { beforeEach, describe, expect, it } from "vitest";

import {
	US_CALC,
	answer_xcall,
	flush,
	install_desk,
	load_address_form,
	load_taxjar_utils,
	make_frm,
	message_html,
	message_text,
	record_dialogs,
} from "./helpers/desk.js";

const MOD = "taxjar_integration.taxjar_integration.taxjar_integration";
const SCOPE_METHOD = `${MOD}.get_company_scope`;
const EXPORT_METHOD = `${MOD}.check_export_destination`;
const NEXUS_METHOD = `${MOD}.check_nexus`;

const TERRITORIES = ["AS", "FM", "GU", "MH", "MP", "PR", "PW", "VI"];
const MILITARY = ["AA", "AE", "AP"];

let frappe;
let taxjar;

beforeEach(() => {
	frappe = install_desk();
	taxjar = load_taxjar_utils();
});

/** The option values, without the leading blank one. */
function codes(options) {
	return options.filter((option) => option.value).map((option) => option.value);
}

describe("the State Code options", () => {
	it("list the states, then the territories, then the military codes", () => {
		const values = codes(taxjar.us_state_code_options());

		expect(values).toHaveLength(62);
		expect(values.slice(0, 51)).toEqual([...taxjar.US_STATE_CODES].sort());
		expect(values.slice(51)).toEqual([...TERRITORIES, ...MILITARY]);
	});

	it("start with a blank option", () => {
		expect(taxjar.us_state_code_options()[0]).toEqual({ label: "", value: "" });
	});

	it("carry the name in each label", () => {
		const options = taxjar.us_state_code_options();

		expect(options).toContainEqual({ label: "AP — Armed Forces Pacific", value: "AP" });
		expect(options).toContainEqual({ label: "PR — Puerto Rico", value: "PR" });
	});

	it("give the fifty states and DC only when asked for states", () => {
		const values = codes(taxjar.us_state_code_options({ states_only: true }));

		expect(values).toHaveLength(51);
		for (const code of [...TERRITORIES, ...MILITARY]) {
			expect(values).not.toContain(code);
		}
	});

	it("leave the exemption codes at the fifty states and DC", () => {
		expect(taxjar.US_STATE_CODES).toHaveLength(51);
		expect(taxjar.US_STATE_CODES).not.toContain("AP");
		expect(taxjar.US_STATE_CODES).not.toContain("PR");
	});
});

describe("a code from the State box", () => {
	it.each([
		["Armed Forces Pacific", "AP"],
		["armed forces europe", "AE"],
		["Armed Forces Americas", "AA"],
		["Puerto Rico", "PR"],
		["U.S. Virgin Islands", "VI"],
		["Federated States of Micronesia", "FM"],
		["ap", "AP"],
	])("reads %s as %s", (state, code) => {
		expect(taxjar.us_state_code_from_name(state)).toBe(code);
	});

	it.each([
		["Virgin Islands, U.S.", "VI"],
		["Virgin Islands", "VI"],
		["Micronesia", "FM"],
		["Armed Forces Middle East", "AE"],
		["Armed Forces Africa", "AE"],
		["Armed Forces Canada", "AE"],
	])("reads the alias %s as %s", (state, code) => {
		expect(taxjar.us_state_code_from_name(state)).toBe(code);
	});

	it("names a military code in full", () => {
		expect(taxjar.region_full_name("US", "AP")).toBe("Armed Forces Pacific");
	});
});

describe("the Address form", () => {
	function open_address(doc = {}) {
		return make_frm({
			doctype: "Address",
			fields: ["taxjar_state_code", "taxjar_region_code"],
			doc: { country: "United States", ...doc },
		});
	}

	it("fills AP from Armed Forces Pacific", async () => {
		const address = load_address_form();
		const frm = open_address({ state: "Armed Forces Pacific" });
		await address.state(frm);

		expect(frm.doc.taxjar_state_code).toBe("AP");
	});

	it("fills the State box when the reader picks PR", async () => {
		const address = load_address_form();
		const frm = open_address({ taxjar_state_code: "PR" });
		await address.taxjar_state_code(frm);

		expect(frm.doc.state).toBe("Puerto Rico");
	});
});

describe("the Create Address dialog", () => {
	function open_dialog() {
		const frm = make_frm({
			doctype: "Sales Invoice",
			company: US_CALC.company,
			doc: { customer: "Acme Inc" },
		});
		const opened = record_dialogs();
		taxjar._open_new_address(frm);
		return opened[0];
	}

	it("offers the military and territory codes", () => {
		const d = open_dialog();
		const box = d.options.fields.find((field) => field.fieldname === "taxjar_state_code");

		expect(box.options).toContainEqual({ label: "AP — Armed Forces Pacific", value: "AP" });
		expect(box.options).toContainEqual({ label: "GU — Guam", value: "GU" });
	});

	it("fills AP from the state the reader typed", async () => {
		const d = open_dialog();
		await d.set_value("state", "Armed Forces Pacific");

		expect(d.get_value("taxjar_state_code")).toBe("AP");
	});

	it("fills the State box when the reader picks VI", async () => {
		const d = open_dialog();
		await d.set_value("taxjar_state_code", "VI");

		expect(d.get_value("state")).toBe("U.S. Virgin Islands");
	});
});

describe("the message strip", () => {
	const MILITARY_REASON = "Armed Forces Pacific is a military address";

	it("gives the same military sentence as the server", () => {
		expect(taxjar.military_no_tax_reason("AP")).toBe(MILITARY_REASON);
		expect(taxjar.military_no_tax_reason("PR")).toBeNull();
	});

	it("offers no nexus link on a saved military sale", () => {
		// No nexus can tax a sale to a military post office, so the link to
		// TaxJar's nexus settings cannot change the outcome.
		const frm = make_frm({ company: US_CALC.company, doc: { customer: "Acme Corp" } });
		taxjar._show_no_nexus_message(frm, MILITARY_REASON);

		expect(message_text(frm)).toContain(`${MILITARY_REASON}, hence no taxes are charged.`);
		expect(message_html(frm)).not.toContain(taxjar.TAXJAR_NEXUS_URL);
	});

	it("says the military sentence before the first save", async () => {
		answer_xcall(frappe, {
			[SCOPE_METHOD]: US_CALC,
			[EXPORT_METHOD]: {},
			[NEXUS_METHOD]: { state: "Armed Forces Pacific", state_code: "AP", country_code: "US" },
		});

		const frm = make_frm({
			company: US_CALC.company,
			is_new: true,
			doc: { customer: "Acme Corp", customer_address: "ADDR-AP" },
		});
		await taxjar.show_no_address_tax_message(frm);
		await flush();

		expect(message_text(frm)).toContain(MILITARY_REASON);
		expect(message_text(frm)).not.toContain("Nexus not configured");
		expect(message_html(frm)).not.toContain(taxjar.TAXJAR_NEXUS_URL);
	});

	it("keeps the nexus link for a territory with no nexus", async () => {
		// Puerto Rico has a sales tax. A seller can add PR as a nexus region
		// in TaxJar, so the link can change the outcome.
		answer_xcall(frappe, {
			[SCOPE_METHOD]: US_CALC,
			[EXPORT_METHOD]: {},
			[NEXUS_METHOD]: { state: "Puerto Rico", state_code: "PR", country_code: "US" },
		});

		const frm = make_frm({
			company: US_CALC.company,
			is_new: true,
			doc: { customer: "Acme Corp", customer_address: "ADDR-PR" },
		});
		await taxjar.show_no_address_tax_message(frm);
		await flush();

		expect(message_text(frm)).toContain("Nexus not configured for Puerto Rico");
		expect(message_html(frm)).toContain(taxjar.TAXJAR_NEXUS_URL);
	});
});
