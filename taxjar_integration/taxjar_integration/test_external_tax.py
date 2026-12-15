"""Sales tax calculated by an integration (issue #38).

An integration imports a sale with the marketplace's tax already on it and sets
taxjar_tax_handling. These tests pin what the app then guarantees: the rows stay
as written, the value follows the sale, and the filing equals the sale.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import UnitTestCase

from taxjar_integration import hooks
from taxjar_integration.taxjar_integration import external_tax
from taxjar_integration.taxjar_integration import taxjar_integration as tj
from taxjar_integration.taxjar_integration.doctype.taxjar_settings.taxjar_settings import get_custom_fields
from taxjar_integration.taxjar_integration.external_tax import (
	CALCULATED_AND_FILED_ELSEWHERE as CFE,
)
from taxjar_integration.taxjar_integration.external_tax import (
	CALCULATED_ELSEWHERE as CE,
)

MOD = "taxjar_integration.taxjar_integration.external_tax"
TJ = "taxjar_integration.taxjar_integration.taxjar_integration"

TAX_HEAD = "21400 - Sales Tax Payable - FI"
SHIP_HEAD = "41200 - Shipping and Freight Income - FI"
SHOPIFY_TAX = "Shopify Tax - FI"
CONFIG = SimpleNamespace(tax_account_head=TAX_HEAD, shipping_account_head=SHIP_HEAD)


class _Meta:
	def __init__(self, fields=None):
		self.fields = set(fields or [external_tax.TAX_HANDLING_FIELD, external_tax.PLATFORM_FIELD])

	def has_field(self, fieldname):
		return fieldname in self.fields


class _Doc(SimpleNamespace):
	"""A document stand-in. frappe._dict will not do: its .items is dict.items."""

	def __init__(self, **kwargs):
		kwargs.setdefault("meta", _Meta())
		kwargs.setdefault("flags", frappe._dict())
		kwargs.setdefault("items", [])
		kwargs.setdefault("taxes", [])
		kwargs.setdefault("company", "Frappe Inc")
		kwargs.setdefault("docstatus", 0)
		kwargs.setdefault("is_return", 0)
		kwargs.setdefault("name", "DOC-1")
		kwargs.setdefault("_new", True)
		super().__init__(**kwargs)

	def get(self, key, default=None):
		return getattr(self, key, default)

	def set(self, key, value):
		setattr(self, key, value)

	def is_new(self):
		return self._new


def _tax(account, amount, name="t1", description="Sales Tax (Shopify)"):
	return frappe._dict(account_head=account, tax_amount=amount, name=name, description=description)


def _account_types(mapping):
	return patch(f"{MOD}._account_type", side_effect=lambda account: mapping.get(account, ""))


class TestResolution(UnitTestCase):
	def test_a_document_with_no_parent_keeps_its_own_value(self):
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling=CE, taxjar_tax_handling_platform=" Shopify ",
			items=[frappe._dict(item_code="W")])
		handling = external_tax.resolve_tax_handling(doc)
		self.assertEqual((handling.value, handling.platform), (CE, "Shopify"))
		self.assertFalse(handling.parents)

	def test_a_delivery_note_takes_its_orders_value(self):
		doc = _Doc(doctype="Delivery Note", taxjar_tax_handling="",
			items=[frappe._dict(against_sales_order="SO-1"), frappe._dict(against_sales_order="SO-1")])
		with patch(f"{MOD}._read_parent", return_value=(CE, "Shopify")) as read:
			handling = external_tax.resolve_tax_handling(doc)
		read.assert_called_once_with("Sales Order", "SO-1")
		self.assertEqual((handling.value, handling.platform, handling.conflict), (CE, "Shopify", None))

	def test_the_parent_wins_over_the_childs_own_value(self):
		doc = _Doc(doctype="Sales Invoice", taxjar_tax_handling=CFE,
			items=[frappe._dict(sales_order="SO-1")])
		with patch(f"{MOD}._read_parent", return_value=(CE, "Shopify")):
			self.assertEqual(external_tax.resolve_tax_handling(doc).value, CE)

	def test_a_credit_note_takes_its_originals_value_even_when_empty(self):
		doc = _Doc(doctype="Sales Invoice", is_return=1, return_against="SINV-1", taxjar_tax_handling=CFE,
			items=[frappe._dict(sales_order="SO-1")])
		with patch(f"{MOD}._read_parent", return_value=("", "")) as read:
			handling = external_tax.resolve_tax_handling(doc)
		read.assert_called_once_with("Sales Invoice", "SINV-1")
		self.assertEqual(handling.value, "")

	def test_an_invoice_of_a_delivery_note_with_no_order_reads_the_delivery_note(self):
		doc = _Doc(doctype="Sales Invoice", items=[frappe._dict(delivery_note="DN-1")])
		with patch(f"{MOD}._read_parent", return_value=(CE, "Shopify")) as read:
			external_tax.resolve_tax_handling(doc)
		read.assert_called_once_with("Delivery Note", "DN-1")

	def test_orders_that_disagree_are_a_conflict_and_keep_the_imported_value(self):
		doc = _Doc(doctype="Sales Invoice",
			items=[frappe._dict(sales_order="SO-1"), frappe._dict(sales_order="SO-2")])
		values = {("Sales Order", "SO-1"): ("", ""), ("Sales Order", "SO-2"): (CE, "Shopify")}
		with patch(f"{MOD}._read_parent", side_effect=lambda *key: values[key]):
			handling = external_tax.resolve_tax_handling(doc)
		self.assertEqual((handling.conflict, handling.value), (external_tax.CONFLICT_ORDERS, CE))

	def test_an_item_added_by_hand_to_an_imported_invoice_is_a_conflict(self):
		doc = _Doc(doctype="Sales Invoice",
			items=[frappe._dict(sales_order="SO-1"), frappe._dict(item_name="Gift Wrap")])
		with patch(f"{MOD}._read_parent", return_value=(CE, "Shopify")):
			handling = external_tax.resolve_tax_handling(doc)
		self.assertEqual(handling.conflict, external_tax.CONFLICT_ITEMS)
		self.assertEqual(handling.conflict_detail["unlinked_items"], ["Gift Wrap"])

	def test_an_item_added_by_hand_to_a_native_invoice_is_not_a_conflict(self):
		doc = _Doc(doctype="Sales Invoice",
			items=[frappe._dict(sales_order="SO-1"), frappe._dict(item_name="Gift Wrap")])
		with patch(f"{MOD}._read_parent", return_value=("", "")):
			self.assertIsNone(external_tax.resolve_tax_handling(doc).conflict)

	def test_the_submit_check_blocks_each_conflict(self):
		for conflict, detail in (
			(external_tax.CONFLICT_ORDERS, {"parents": [{"name": "SO-1", "value": CE, "platform": "Shopify"},
				{"name": "SO-2", "value": "", "platform": ""}]}),
			(external_tax.CONFLICT_ITEMS, {"parents": [{"name": "SO-1"}], "unlinked_items": ["Gift Wrap"]}),
		):
			doc = _Doc(doctype="Sales Invoice")
			doc.flags.taxjar_tax_handling = external_tax.TaxHandling(
				value=CE, platform="Shopify", conflict=conflict, conflict_detail=detail)
			with self.assertRaises(frappe.ValidationError):
				external_tax.validate_tax_handling_consistency(doc)


class TestWhoMaySetIt(UnitTestCase):
	def _apply(self, doc, stored, user="sales@example.test", roles=("Sales User",)):
		with (
			patch(f"{MOD}._stored_value", return_value=stored),
			patch("frappe.session", SimpleNamespace(user=user)),
			patch("frappe.get_roles", return_value=list(roles)),
			patch(f"{MOD}._remove_own_taxjar_rows") as remove,
		):
			external_tax.apply_tax_handling(doc)
		return remove

	def test_a_sales_user_cannot_change_a_saved_documents_value(self):
		doc = _Doc(doctype="Sales Invoice", taxjar_tax_handling=CFE, _new=False)
		self._apply(doc, stored=("", ""))
		self.assertEqual(doc.taxjar_tax_handling, "")

	def test_a_system_manager_can_and_the_taxjar_row_goes(self):
		doc = _Doc(doctype="Sales Invoice", taxjar_tax_handling=CE, taxjar_tax_handling_platform="Shopify", _new=False)
		remove = self._apply(doc, stored=("", ""), roles=("System Manager",))
		self.assertEqual(doc.taxjar_tax_handling, CE)
		remove.assert_called_once_with(doc)

	def test_an_integration_saving_with_ignore_permissions_can(self):
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling=CE, _new=False)
		doc.flags.ignore_permissions = True
		self._apply(doc, stored=("", ""))
		self.assertEqual(doc.taxjar_tax_handling, CE)

	def test_a_new_document_keeps_the_value_it_was_made_with(self):
		# Integrations, duplicates and amendments all arrive this way.
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling=CFE, taxjar_tax_handling_platform="Amazon")
		self._apply(doc, stored=None)
		self.assertEqual((doc.taxjar_tax_handling, doc.taxjar_tax_handling_platform), (CFE, "Amazon"))

	def test_an_unknown_value_is_refused(self):
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling="Calculated Elsewhere")
		with self.assertRaises(frappe.ValidationError):
			self._apply(doc, stored=None)

	def test_the_platform_is_cleared_when_there_is_no_value(self):
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling="", taxjar_tax_handling_platform="Shopify")
		self._apply(doc, stored=None)
		self.assertEqual(doc.taxjar_tax_handling_platform, "")

	def test_only_the_row_taxjar_wrote_is_removed(self):
		doc = _Doc(doctype="Sales Order", taxes=[
			_tax(TAX_HEAD, 9.66, description=tj.TAXJAR_ROW_DESCRIPTION),
			_tax(TAX_HEAD, 8.88, description="NY Sales Tax (Shopify)"),
		])
		with patch(f"{TJ}.get_company_config", return_value=CONFIG):
			external_tax._remove_own_taxjar_rows(doc)
		self.assertEqual([t.tax_amount for t in doc.taxes], [8.88])


class TestCalculationGuard(UnitTestCase):
	def test_a_native_document_is_calculated_as_today(self):
		self.assertFalse(external_tax.skip_calculation_for_external_tax(_Doc(doctype="Sales Order", taxjar_tax_handling="")))

	def test_set_sales_tax_leaves_imported_rows_alone_and_calls_nobody(self):
		rows = [_tax(SHOPIFY_TAX, 8.88), _tax(TAX_HEAD, 2.0, description="NY tax (Shopify)")]
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling=CE, taxes=list(rows),
			meta=_Meta([external_tax.TAX_HANDLING_FIELD, "taxjar_nexus_reason", "taxjar_has_nexus"]),
			taxjar_nexus_reason="Nexus in New York", taxjar_has_nexus=1)
		with (
			patch(f"{TJ}.get_company_config", return_value=CONFIG),
			patch(f"{TJ}.company_scope") as scope,
			patch(f"{TJ}._ask_taxjar") as ask,
			patch(f"{TJ}.log_taxjar_call") as log,
		):
			tj.set_sales_tax(doc, "validate")
		scope.assert_not_called()
		ask.assert_not_called()
		log.assert_not_called()
		self.assertEqual(doc.taxes, rows)
		self.assertEqual((doc.taxjar_nexus_reason, doc.taxjar_has_nexus), ("", 0))

	def test_a_company_with_no_taxjar_setup_gets_no_status_written(self):
		doc = _Doc(doctype="Sales Order", taxjar_tax_handling=CE, taxjar_nexus_reason="kept",
			meta=_Meta([external_tax.TAX_HANDLING_FIELD, "taxjar_nexus_reason"]))
		with patch(f"{TJ}.get_company_config", return_value=None):
			self.assertTrue(external_tax.skip_calculation_for_external_tax(doc))
		self.assertEqual(doc.taxjar_nexus_reason, "kept")

	def test_the_extra_charges_preview_is_empty_for_an_imported_document(self):
		data = {"doctype": "Sales Order", "company": "Frappe Inc", "taxjar_tax_handling": CE,
			"taxes": [{"account_head": SHOPIFY_TAX, "tax_amount": 8.88}], "items": []}
		with (
			patch(f"{TJ}.require_permission"),
			patch(f"{TJ}.company_scope", return_value=SimpleNamespace(calculates=True)),
			patch(f"{TJ}._classify_foreign_tax_rows") as classify,
		):
			self.assertEqual(tj.preview_foreign_tax_rows(data), {"foreign_rows": []})
		classify.assert_not_called()


class TestRowClasses(UnitTestCase):
	def test_each_row_lands_in_its_class(self):
		doc = _Doc(taxes=[
			_tax(SHOPIFY_TAX, 8.88), _tax(TAX_HEAD, 1.0), _tax(SHIP_HEAD, 5.0),
			_tax("Gift Wrap - FI", 3.0), _tax("Marketplace Fee - FI", -2.0),
		])
		with _account_types({SHOPIFY_TAX: "Tax", "Gift Wrap - FI": "Income Account"}):
			rows = external_tax.classify_imported_rows(doc, CONFIG)
		self.assertEqual((rows.sales_tax, rows.shipping, rows.negative_total), (9.88, 5.0, 2.0))
		self.assertEqual([r.account_head for r in rows.fees], ["Gift Wrap - FI"])

	def test_a_positive_row_on_an_untyped_account_holds_the_filing(self):
		doc = _Doc(taxes=[_tax("Amazon Tax - FI", 4.0)])
		with _account_types({}), self.assertRaises(external_tax.FilingHold) as hold:
			external_tax.classify_imported_rows(doc, CONFIG)
		self.assertEqual(hold.exception.action, {"doctype": "Account", "name": "Amazon Tax - FI"})


def _order(tax=17.76, qty=2, billed_amt=0.0, details=()):
	return _Doc(doctype="Sales Order", name="SO-1",
		items=[frappe._dict(name="soi-1", qty=qty, rate=100.0, net_amount=100.0 * qty, billed_amt=billed_amt)],
		taxes=[_tax(SHOPIFY_TAX, tax, name="tax-1")],
		item_wise_tax_details=list(details))


def _invoice(qty=1, tax=17.76, docstatus=1, name="SINV-1"):
	return _Doc(doctype="Sales Invoice", name=name, docstatus=docstatus,
		items=[frappe._dict(sales_order="SO-1", so_detail="soi-1", qty=qty, net_amount=100.0 * qty)],
		taxes=[_tax(SHOPIFY_TAX, tax)])


class TestFiledTax(UnitTestCase):
	"""ERPNext copies an "Actual" row in full to every partial invoice."""

	def _file(self, invoice, order, already_filed=0.0):
		with (
			_account_types({SHOPIFY_TAX: "Tax"}),
			patch("frappe.get_doc", return_value=order),
			patch(f"{MOD}._filed_tax_for_order", return_value=already_filed),
		):
			return external_tax.imported_tax_to_file(invoice, CONFIG)

	def test_the_first_half_of_an_order_files_half_its_tax(self):
		# on_submit has already counted this invoice: 1 of 2 billed.
		filed = self._file(_invoice(qty=1), _order(billed_amt=100.0))
		self.assertEqual((filed.amount, filed.booked), (8.88, 17.76))
		self.assertTrue(filed.is_partial)

	def test_the_last_invoice_takes_what_is_left(self):
		filed = self._file(_invoice(qty=1, name="SINV-2"), _order(billed_amt=200.0), already_filed=8.88)
		self.assertEqual(filed.amount, 8.88)

	def test_a_rounding_remainder_goes_to_the_last_invoice(self):
		order = _Doc(doctype="Sales Order", name="SO-1",
			items=[frappe._dict(name="soi-1", qty=3, rate=100.0, net_amount=300.0, billed_amt=300.0)],
			taxes=[_tax(SHOPIFY_TAX, 10.00, name="tax-1")], item_wise_tax_details=[])
		filed = self._file(_invoice(qty=1, tax=10.00, name="SINV-3"), order, already_filed=6.66)
		self.assertEqual(filed.amount, 3.34)

	def test_never_more_than_the_invoices_own_rows(self):
		# Unicommerce writes each package's own tax, already in proportion.
		filed = self._file(_invoice(qty=1, tax=8.00), _order(billed_amt=100.0))
		self.assertEqual(filed.amount, 8.00)

	def test_never_more_than_the_order_has_left(self):
		filed = self._file(_invoice(qty=1), _order(billed_amt=200.0), already_filed=17.76)
		self.assertEqual(filed.amount, 0.0)

	def test_an_invoice_with_no_order_files_its_rows(self):
		invoice = _Doc(doctype="Sales Invoice", items=[frappe._dict(qty=1)], taxes=[_tax(SHOPIFY_TAX, 4.0)])
		with _account_types({SHOPIFY_TAX: "Tax"}):
			self.assertEqual(external_tax.imported_tax_to_file(invoice, CONFIG).amount, 4.0)

	def test_item_wise_detail_decides_the_share_when_it_adds_up(self):
		order = _Doc(doctype="Sales Order", name="SO-1",
			items=[frappe._dict(name="soi-1", qty=1, rate=100.0, net_amount=100.0, billed_amt=0.0),
				frappe._dict(name="soi-2", qty=1, rate=100.0, net_amount=100.0, billed_amt=0.0)],
			taxes=[_tax(SHOPIFY_TAX, 10.0, name="tax-1")],
			item_wise_tax_details=[frappe._dict(item_row="soi-1", tax_row="tax-1", amount=8.0),
				frappe._dict(item_row="soi-2", tax_row="tax-1", amount=2.0)])
		invoice = _invoice(qty=1, tax=10.0, docstatus=0)
		filed = self._file(invoice, order)
		self.assertEqual(filed.amount, 8.0)

	def test_line_tax_adds_up_to_the_filed_total(self):
		lines = [{"unit_price": 10, "quantity": 1}, {"unit_price": 20, "quantity": 1}, {"unit_price": 70, "quantity": 1}]
		external_tax.spread_tax_over_lines(lines, 10.01)
		self.assertAlmostEqual(sum(li["sales_tax"] for li in lines), 10.01, places=2)
		refund = [{"unit_price": 100, "quantity": -1}, {"unit_price": 50, "quantity": -1}]
		external_tax.spread_tax_over_lines(refund, -9.0)
		self.assertEqual([li["sales_tax"] for li in refund], [-6.0, -3.0])

	def test_a_refund_files_the_returned_share_of_what_its_original_filed(self):
		credit = _Doc(doctype="Sales Invoice", is_return=1, net_total=-100.0, taxes=[_tax(SHOPIFY_TAX, -17.76)])
		original = _Doc(doctype="Sales Invoice", net_total=100.0, taxjar_filed_sales_tax=8.88, taxes=[])
		with _account_types({SHOPIFY_TAX: "Tax"}), patch("frappe.get_doc", return_value=original):
			self.assertEqual(external_tax.refund_tax_to_file(credit, "SINV-1", CONFIG), -8.88)


class TestDestinationAndDate(UnitTestCase):
	def test_the_documents_own_address_comes_first(self):
		doc = _Doc(shipping_address_name="SHIP", customer_address="BILL", customer="C")
		self.assertEqual(external_tax.destination_address_name(doc), "SHIP")
		doc.shipping_address_name = None
		self.assertEqual(external_tax.destination_address_name(doc), "BILL")

	def test_the_customers_address_only_when_it_has_exactly_one(self):
		doc = _Doc(customer="C")
		with patch("frappe.get_all", return_value=["A1"]), patch("frappe.db.get_value", return_value=0):
			self.assertEqual(external_tax.destination_address_name(doc), "A1")
		with patch("frappe.get_all", return_value=["A1", "A2"]), patch("frappe.db.get_value", return_value=0):
			self.assertIsNone(external_tax.destination_address_name(doc))

	def test_the_hold_says_whether_the_customer_has_none_or_several(self):
		doc = _Doc(name="SINV-1", customer="C", customer_name="Buyer")
		with patch("frappe.get_all", return_value=[]):
			self.assertEqual(
				external_tax.no_destination_hold(doc).message,
				"This invoice has no address, please add an address to Buyer.",
			)
		with patch("frappe.get_all", return_value=["A1", "A2"]), patch("frappe.db.get_value", return_value=0):
			self.assertEqual(
				external_tax.no_destination_hold(doc).message,
				"This invoice has no address, please select one of the addresses of Buyer.",
			)

	def test_a_credit_note_names_its_failed_original(self):
		self.assertEqual(
			external_tax.waiting_message("SINV-1", "Failed"),
			"The original transaction SINV-1 failed to sync with TaxJar, once it is synced the credit "
			"note will automatically sync.",
		)
		self.assertEqual(
			external_tax.waiting_message("SINV-1", "Queued"),
			"The original transaction SINV-1 is not synced with TaxJar yet, once it is synced the credit "
			"note will automatically sync.",
		)

	def test_an_order_invoice_is_dated_on_the_order(self):
		doc = _Doc(posting_date="2026-02-02", items=[frappe._dict(sales_order="SO-1")])
		with patch("frappe.db.get_value", return_value="2026-01-31"):
			self.assertEqual(external_tax.transaction_date(doc), "2026-01-31")
		doc.is_return = 1
		self.assertEqual(external_tax.transaction_date(doc), "2026-02-02")


class TestFilingPaths(UnitTestCase):
	def _scope(self, files=True):
		return SimpleNamespace(files=files, reason=None, calculates=True, files_exports=False)

	def test_filed_elsewhere_is_excluded_at_submit_before_the_export_check(self):
		doc = _Doc(doctype="Sales Invoice", taxjar_tax_handling=CFE)
		doc.db_set = MagicMock()
		with (
			patch(f"{TJ}.company_scope", return_value=self._scope()),
			patch(f"{TJ}._export_is_excluded") as export,
			patch(f"{TJ}._publish_transaction_update"),
			patch("frappe.enqueue") as enqueue,
		):
			tj.enqueue_taxjar_sync(doc, "on_submit")
		export.assert_not_called()
		enqueue.assert_not_called()
		fields = doc.db_set.call_args.args[0]
		self.assertEqual((fields["taxjar_sync_status"], fields["taxjar_exclusion_reason"]),
			("Excluded", tj.EXCLUSION_FILED_ELSEWHERE))

	def test_cancelling_a_sale_filed_elsewhere_sends_nothing(self):
		doc = _Doc(doctype="Sales Invoice", taxjar_tax_handling=CFE)
		doc.db_set = MagicMock()
		with patch(f"{TJ}.company_scope", return_value=self._scope()), patch("frappe.enqueue") as enqueue:
			tj.enqueue_taxjar_delete(doc, "on_cancel")
		enqueue.assert_not_called()
		doc.db_set.assert_not_called()

	def test_the_submit_checks_never_stop_an_imported_sale(self):
		for handling in (CE, CFE):
			doc = _Doc(doctype="Sales Invoice", taxjar_tax_handling=handling, is_return=1, return_against=None,
				shipping_address_name=None, customer_address=None)
			with patch(f"{TJ}.company_scope", return_value=self._scope()):
				tj.validate_taxable_destination(doc)
				tj.validate_return_against(doc, "validate")
				doc.return_against = "SINV-1"
				tj.validate_return_original_synced(doc, "before_submit")

	def test_the_sync_button_refuses_a_sale_filed_elsewhere(self):
		values = {
			("company", "docstatus", "taxjar_exclusion_reason"): ("Frappe Inc", 1, tj.EXCLUSION_FILED_ELSEWHERE),
		}

		def get_value(doctype, name, fields, *args, **kwargs):
			return values.get(tuple(fields) if isinstance(fields, list) else fields, "Amazon")

		with (
			patch(f"{TJ}.require_permission"),
			patch("frappe.db.get_value", side_effect=get_value),
			patch(f"{TJ}.company_scope", return_value=self._scope()),
			patch(f"{TJ}.sync_transaction_to_taxjar") as sync,
			self.assertRaises(frappe.ValidationError),
		):
			tj.resync_transaction("SINV-1")
		sync.assert_not_called()

	def test_the_new_exclusion_reason_is_a_field_option(self):
		self.assertIn(tj.EXCLUSION_FILED_ELSEWHERE, tj.TRANSACTION_EXCLUSION_REASONS)


class TestWiring(UnitTestCase):
	def test_the_value_is_resolved_before_every_validate_hook(self):
		events = hooks.doc_events[("Quotation", "Sales Order", "Delivery Note", "Sales Invoice")]
		before = events["before_validate"]
		self.assertEqual(before[-1], f"{MOD}.apply_tax_handling")
		self.assertIn(f"{MOD}.validate_tax_handling_consistency", events["before_submit"])

	def test_the_fields_are_read_only_copied_and_on_all_four_doctypes(self):
		fields = get_custom_fields()
		for doctype in external_tax.HANDLING_DOCTYPES:
			by_name = {f["fieldname"]: f for f in fields[doctype]}
			for fieldname in (external_tax.TAX_HANDLING_FIELD, external_tax.PLATFORM_FIELD):
				field = by_name[fieldname]
				self.assertEqual(field.get("read_only"), 1, (doctype, fieldname))
				self.assertFalse(field.get("no_copy"), (doctype, fieldname))
				self.assertFalse(field.get("allow_on_submit"), (doctype, fieldname))
			self.assertEqual(by_name[external_tax.TAX_HANDLING_FIELD]["options"].split("\n")[1:],
				list(external_tax.TAX_HANDLING_VALUES))
			# The exemption section hides while the value is set (D21).
			self.assertIn("taxjar_tax_handling", by_name["taxjar_exemption_section"]["depends_on"])

	def test_the_contract_values_never_change(self):
		self.assertEqual(external_tax.TAX_HANDLING_VALUES,
			("Calculated Elsewhere, Filed by ERPNext", "Calculated and Filed Elsewhere"))


class TestSendRefundNow(UnitTestCase):
	def _doc(self, **fields):
		base = dict(doctype="Sales Invoice", docstatus=1, is_return=1, taxjar_tax_handling=CE,
			taxjar_sync_status="Queued", return_against="SINV-1")
		return _Doc(**{**base, **fields})

	def test_it_refuses_anything_but_a_waiting_imported_refund(self):
		for fields in ({"is_return": 0}, {"taxjar_sync_status": "Synced"}, {"taxjar_tax_handling": CFE}):
			with (
				patch(f"{TJ}.require_permission"),
				patch(f"{MOD}.resolve_tax_handling", return_value=external_tax.TaxHandling(value=fields.get("taxjar_tax_handling", CE))),
				patch("frappe.get_doc", return_value=self._doc(**fields)),
				patch(f"{TJ}.sync_transaction_to_taxjar") as sync,
				self.assertRaises(frappe.ValidationError),
			):
				tj.send_refund_now("SINV-RET-1")
			sync.assert_not_called()

	def test_it_files_the_waiting_refund_once_and_clears_the_flag(self):
		seen = []
		with (
			patch(f"{TJ}.require_permission"),
			patch(f"{MOD}.resolve_tax_handling", return_value=external_tax.TaxHandling(value=CE)),
			patch("frappe.get_doc", return_value=self._doc()),
			patch(f"{TJ}.sync_transaction_to_taxjar", side_effect=lambda name: seen.append(frappe.flags.taxjar_send_refund_now)),
			patch("frappe.db.get_value", return_value="Synced"),
		):
			self.assertEqual(tj.send_refund_now("SINV-RET-1"), "Synced")
		self.assertEqual(seen, [True])
		self.assertFalse(frappe.flags.taxjar_send_refund_now)


class TestAmendWithAddress(UnitTestCase):
	def _doc(self, **fields):
		base = dict(doctype="Sales Invoice", name="SINV-1", docstatus=1, customer="C", customer_name="Buyer",
			taxjar_tax_handling=CE, shipping_address_name=None, customer_address=None)
		doc = _Doc(**{**base, **fields})
		doc.check_permission = MagicMock()
		doc.cancel = MagicMock()
		return doc

	def _call(self, doc, address="A2", handling=CE):
		amended = _Doc(name="SINV-1-1")
		amended.insert = MagicMock()
		with (
			patch(f"{MOD}.resolve_tax_handling", return_value=external_tax.TaxHandling(value=handling)),
			patch("frappe.get_doc", return_value=doc),
			patch(f"{MOD}.customer_address_names", return_value=["A1", "A2"]),
			patch("frappe.copy_doc", return_value=amended),
			patch("frappe.contacts.doctype.address.address.get_address_display", return_value="2 Side St"),
		):
			return tj.amend_with_address("SINV-1", address), amended

	def test_it_cancels_and_amends_with_the_address(self):
		doc = self._doc()
		name, amended = self._call(doc)
		self.assertEqual(name, "SINV-1-1")
		doc.check_permission.assert_called_once_with("cancel")
		doc.cancel.assert_called_once()
		self.assertEqual(
			(amended.amended_from, amended.shipping_address_name, amended.shipping_address),
			("SINV-1", "A2", "2 Side St"),
		)
		amended.insert.assert_called_once()

	def test_it_refuses_an_address_of_another_customer(self):
		doc = self._doc()
		with self.assertRaises(frappe.ValidationError):
			self._call(doc, address="OTHER")
		doc.cancel.assert_not_called()

	def test_it_refuses_an_invoice_that_does_not_need_one(self):
		for fields, handling in (({"docstatus": 0}, CE), ({"customer_address": "BILL"}, CE), ({}, CFE)):
			doc = self._doc(**fields)
			with self.assertRaises(frappe.ValidationError):
				self._call(doc, handling=handling)
			doc.cancel.assert_not_called()


class TestLooksImported(UnitTestCase):
	"""The signs behind the orange strip of a sale with no Tax Handling."""

	def _linked(self, doctype, link, order="SO-1", has_field=True, is_amazon=True):
		doc = _Doc(doctype=doctype, items=[frappe._dict({link: order}), frappe._dict({link: order})])
		fields = [external_tax.AMAZON_ORDER_FIELD] if has_field else ["customer"]
		with (
			patch("frappe.get_meta", return_value=_Meta(fields)),
			patch("frappe.db.exists", return_value="SO-1" if is_amazon else None) as exists,
		):
			return external_tax.looks_imported(doc), exists

	def test_the_tax_category_and_the_tax_rows_are_signs(self):
		row = frappe._dict(dont_recompute_tax=1)
		self.assertTrue(
			external_tax.looks_imported(
				_Doc(doctype="Sales Order", tax_category=external_tax.IMPORTED_TAX_CATEGORY)
			)
		)
		self.assertTrue(external_tax.looks_imported(_Doc(doctype="Sales Order", taxes=[row])))

	def test_an_amazon_order_looks_imported_by_its_order_id(self):
		self.assertTrue(
			external_tax.looks_imported(_Doc(doctype="Sales Order", amazon_order_id="111-0000001-0000001"))
		)

	def test_the_documents_of_an_amazon_order_look_imported(self):
		for doctype, link in (("Delivery Note", "against_sales_order"), ("Sales Invoice", "sales_order")):
			with self.subTest(doctype=doctype):
				result, exists = self._linked(doctype, link)
				self.assertTrue(result)
				self.assertEqual(exists.call_args.args[1]["name"], ["in", ["SO-1"]])

	def test_a_native_sale_does_not_look_imported(self):
		native_row = frappe._dict(dont_recompute_tax=0)
		for doctype in ("Quotation", "Sales Order"):
			with self.subTest(doctype=doctype):
				self.assertFalse(external_tax.looks_imported(_Doc(doctype=doctype, taxes=[native_row])))
		self.assertFalse(self._linked("Sales Invoice", "sales_order", is_amazon=False)[0])

	def test_no_query_without_the_field_or_without_an_order(self):
		for kwargs in ({"has_field": False}, {"order": None}):
			with self.subTest(**kwargs):
				result, exists = self._linked("Sales Invoice", "sales_order", **kwargs)
				self.assertFalse(result)
				exists.assert_not_called()

	def test_the_form_gets_the_double_tax_of_an_amazon_order(self):
		doc = _Doc(
			doctype="Sales Order",
			amazon_order_id="111-0000001-0000001",
			taxes=[
				_tax("Amazon Tax - FI", 8.88, name="t1", description="Tax for MUG-1"),
				_tax("Amazon Commission - FI", -15, name="t2", description="Commission for MUG-1"),
				_tax(TAX_HEAD, 8.33, name="t3", description=tj.TAXJAR_ROW_DESCRIPTION),
			],
		)
		with patch(f"{TJ}.get_company_config", return_value=CONFIG):
			summary = external_tax.onload_summary(doc)
		self.assertTrue(summary["looks_imported"])
		self.assertEqual(summary["double_tax"], {"taxjar": 8.33, "imported": 8.88})
