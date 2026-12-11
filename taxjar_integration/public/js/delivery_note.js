frappe.ui.form.on("Delivery Note", {
	// The imported tax is shown again from the saved document (issue #38).
	after_save(frm) {
		taxjar_integration.reset_imported_item_changes(frm);
	},

	// A document that mixes tax handling is fixed in a dialog, then submitted.
	before_submit(frm) {
		return taxjar_integration.confirm_tax_handling_before_submit(frm);
	},

	refresh(frm) {
		taxjar_integration.toggle_taxjar_ui(frm);
		taxjar_integration.render_shipping_taxability(frm);
		taxjar_integration.render_tax_breakdown(frm);
		taxjar_integration.render_status_cards(frm);
		taxjar_integration.render_addresses(frm);
		taxjar_integration.render_derived_from(frm);
		taxjar_integration.show_no_address_tax_message(frm);
		taxjar_integration.apply_region_exemption(frm);
	},

	// Destination decides whether the customer's region-scoped exemption
	// applies, so both address fields re-evaluate it - and both re-ask about
	// nexus, which the same destination decides.
	shipping_address_name(frm) {
		taxjar_integration.apply_region_exemption(frm);
		taxjar_integration.show_no_address_tax_message(frm);
	},

	customer_address(frm) {
		taxjar_integration.apply_region_exemption(frm);
		taxjar_integration.show_no_address_tax_message(frm);
	},

	validate(frm) {
		return taxjar_integration
			// First: an imported draft whose items changed asks about its tax.
			.confirm_imported_items_changed(frm)
			.then(() => taxjar_integration.confirm_foreign_tax_rows(frm))
			.then(() => taxjar_integration.check_shipping_address(frm))
			// After the picker, not before it: this reads the fields of the
			// address the document ends up with, and that one may have just
			// been chosen.
			.then(() => taxjar_integration.check_destination_address(frm));
	},
});

// An imported draft whose items change keeps its imported tax: say so (issue #38).
frappe.ui.form.on("Delivery Note Item", taxjar_integration.imported_item_events());
