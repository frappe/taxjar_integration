"""Tax derived from Sales Orders (issue #37).

The fixtures copy what TaxJar answered for a live New York City order: 8.875%,
made of 4% state and 4.875% city, with clothing under $110 exempt.
"""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import UnitTestCase

from taxjar_integration.taxjar_integration import derived_tax
from taxjar_integration.taxjar_integration.derived_tax import (
	SalesOrderDerivation,
	_derive_line,
	_Order,
	_ratio,
	derive_tax_data,
)

MOD = "taxjar_integration.taxjar_integration.derived_tax"


class _Doc(SimpleNamespace):
	"""A document stand-in. frappe._dict will not do: its .items is dict.items."""

	def get(self, key, default=None):
		return getattr(self, key, default)
NYC = [("State", 0.04, "NY"), ("City", 0.04875, "NEW YORK CITY")]


def _laptop(qty=3, discount=0):
	return {"id": 1, "quantity": qty, "product_tax_code": None, "product_identifier": "LAPTOP",
		"unit_price": 100.0, **({"discount": discount} if discount else {})}


def _tshirt(qty=2):
	return {"id": 2, "quantity": qty, "product_tax_code": "20010", "product_identifier": "TSHIRT", "unit_price": 50.0}


def _answer(line_id, taxable, tax, rates=NYC):
	rows = [{"jurisdiction": label, "rate": rate, "taxable_amount": taxable, "tax_amount": round(taxable * rate, 2)}
		for label, rate, _ in rates] if taxable else []
	return {"id": str(line_id), "taxable_amount": taxable, "tax_collectable": tax, "breakdown": rows}


def _order(shipping=0, freight_taxable=1, lines=None, answers=None, total=None):
	"""An _Order for 3 laptops at 100 and 2 T-shirts at 50, shipped to New York City."""
	lines = lines or [_laptop(), _tshirt()]
	answers = answers or [_answer(1, 300.0, 26.63), _answer(2, 0, 0)]
	exact = sum(Decimal(str(a["taxable_amount"])) * Decimal("0.08875") for a in answers)
	if freight_taxable:
		exact += Decimal(str(shipping)) * Decimal("0.08875")
	breakdown = {
		"totals": {"rate": 0.08875, "amount_to_collect": total if total is not None else float(derived_tax._cents(exact)),
			"taxable_amount": 300.0},
		"transaction": [{"jurisdiction": label, "rate": rate, "name": name, "tax_amount": 0} for label, rate, name in NYC],
		"line_items": answers,
	}
	order = _Doc(
		name="SO-1",
		items=[frappe._dict(name=f"soi-{line['id']}", idx=line["id"]) for line in lines],
		taxjar_freight_taxable=freight_taxable,
		taxjar_tax_source="destination",
	)
	return _Order(order, {"line_items": lines, "shipping": shipping}, breakdown)


def _doc(items, **fields):
	return _Doc(**{"company": "Frappe Inc", "currency": "USD", "items": items, **fields})


def _item(idx=1, so_detail="soi-1"):
	return frappe._dict(idx=idx, so_detail=so_detail, against_sales_order="SO-1")


def _request(*lines, shipping=0):
	return {"to_state": "NY", "line_items": list(lines), "shipping": shipping, "amount": 0}


def _derive(doc, tax_dict, order):
	with patch(f"{MOD}._Order.load", return_value=order), patch(f"{MOD}._has_foreign_rows", return_value=False):
		return derive_tax_data(doc, tax_dict, MagicMock())


class TestLineMath(UnitTestCase):
	def test_one_laptop_of_three_rounds_half_up(self):
		# 100 x 8.875% = 8.875, which TaxJar answers as 8.88.
		line = _derive_line(1, Decimal(1) / Decimal(3), {"answer": _answer(1, 300.0, 26.63)})
		self.assertEqual(line.tax_collectable, 8.88)
		self.assertEqual(line.taxable_amount, 100.0)
		self.assertEqual(line.state_amount, 4.0)
		self.assertEqual(line.city_amount, 4.88)

	def test_half_a_cent_rounds_up_not_to_even(self):
		# Banker's rounding would give 0.12.
		answer = {"taxable_amount": 1.0, "tax_collectable": 0.13,
			"breakdown": [{"jurisdiction": "State", "rate": 0.125, "taxable_amount": 1.0}]}
		self.assertEqual(_derive_line(1, Decimal(1), {"answer": answer}).tax_collectable, 0.13)

	def test_an_exempt_line_has_no_tax(self):
		line = _derive_line(2, Decimal(1) / Decimal(2), {"answer": _answer(2, 0, 0)})
		self.assertEqual(line.tax_collectable, 0)


class TestRatio(UnitTestCase):
	def test_part_of_the_same_line(self):
		self.assertEqual(_ratio(_laptop(qty=1), _laptop(qty=3)), Decimal(1) / Decimal(3))

	def test_another_price_is_another_sale(self):
		self.assertIsNone(_ratio({**_laptop(qty=1), "unit_price": 90.0}, _laptop()))

	def test_another_tax_category_is_another_sale(self):
		self.assertIsNone(_ratio({**_laptop(qty=1), "product_tax_code": "20010"}, _laptop()))

	def test_another_discount_per_unit_is_another_sale(self):
		self.assertIsNone(_ratio(_laptop(qty=1, discount=5), _laptop(qty=3, discount=30)))

	def test_the_same_discount_per_unit_matches(self):
		self.assertEqual(_ratio(_laptop(qty=1, discount=10), _laptop(qty=3, discount=30)), Decimal(1) / Decimal(3))

	def test_a_return_is_not_derived(self):
		self.assertIsNone(_ratio(_laptop(qty=-1), _laptop()))


class TestOrderChecks(UnitTestCase):
	def test_an_order_matches_its_own_answer(self):
		self.assertTrue(_order().is_self_consistent())

	def test_a_stored_line_the_math_cannot_give_back_stops_derivation(self):
		self.assertFalse(_order(answers=[_answer(1, 300.0, 26.62), _answer(2, 0, 0)]).is_self_consistent())

	def test_a_total_the_math_cannot_give_back_stops_derivation(self):
		self.assertFalse(_order(total=26.70).is_self_consistent())

	def test_a_jurisdiction_outside_the_us_stops_derivation(self):
		answer = {**_answer(1, 300.0, 15.0), "breakdown": [{"jurisdiction": "GST", "rate": 0.05, "taxable_amount": 300.0}]}
		self.assertFalse(_order(answers=[answer, _answer(2, 0, 0)]).is_self_consistent())

	def test_taxed_freight_needs_every_line_taxed(self):
		# Some states tax freight in proportion to the taxable goods.
		self.assertFalse(_order(shipping=20).shipping_scales())

	def test_taxed_freight_on_fully_taxed_lines_scales(self):
		order = _order(shipping=20, lines=[_laptop()], answers=[_answer(1, 300.0, 26.63)])
		self.assertTrue(order.shipping_scales())

	def test_untaxed_freight_always_scales(self):
		self.assertTrue(_order(shipping=20, freight_taxable=0).shipping_scales())


class TestOrderLoad(UnitTestCase):
	def _load(self, stored_hash="h", request_hash="h", order_basis="NY", doc_basis="NY", current=True):
		order = _Doc(name="SO-1", docstatus=1, company="Frappe Inc", currency="USD", taxjar_has_nexus=1,
			taxjar_request_hash=stored_hash, items=[])
		with patch(f"{MOD}.frappe.get_doc", return_value=order), \
			patch(f"{MOD}._has_foreign_rows", return_value=False), \
			patch(f"{MOD}._stored_breakdown", return_value=_order().breakdown), \
			patch(f"{MOD}._request_for", return_value=_request(_laptop(), _tshirt()) | {"to_state": order_basis}), \
			patch(f"{MOD}.tax_request_hash", return_value=request_hash), \
			patch(f"{MOD}.stored_tax_is_current", return_value=current), \
			patch(f"{MOD}._Order.is_self_consistent", return_value=True):
			return _Order.load("SO-1", _doc([]), _request(_laptop(1)) | {"to_state": doc_basis}, MagicMock())

	def test_a_current_order_loads(self):
		self.assertIsNotNone(self._load())

	def test_an_order_priced_before_the_request_hash_is_not_used(self):
		self.assertIsNone(self._load(stored_hash=None))

	def test_an_order_that_would_send_another_request_is_not_used(self):
		self.assertIsNone(self._load(request_hash="other"))

	def test_an_order_from_last_month_is_not_used(self):
		self.assertIsNone(self._load(current=False))

	def test_another_destination_is_not_derived(self):
		self.assertIsNone(self._load(doc_basis="NJ"))


class TestDerivation(UnitTestCase):
	def test_one_laptop_of_three(self):
		data = _derive(_doc([_item()]), _request(_laptop(qty=1)), _order())
		self.assertEqual(data.amount_to_collect, 8.88)
		self.assertEqual(data.derived_from, ["SO-1"])
		self.assertEqual(data.breakdown.line_items[0].tax_collectable, 8.88)
		self.assertAlmostEqual(data.breakdown.state_tax_collectable + data.breakdown.city_tax_collectable, 8.88, places=2)

	def test_the_total_rounds_once_like_taxjar(self):
		# 8.875 on the laptop and 0.8875 on 10 of shipping: 9.7625, so 9.76.
		order = _order(shipping=20, lines=[_laptop()], answers=[_answer(1, 300.0, 26.63)])
		data = _derive(_doc([_item()]), _request(_laptop(qty=1), shipping=10), order)
		self.assertEqual(data.amount_to_collect, 9.76)
		self.assertAlmostEqual(data.breakdown.state_tax_collectable + data.breakdown.city_tax_collectable, 9.76, places=2)

	def test_a_return_is_not_derived(self):
		self.assertIsNone(_derive(_doc([_item()], is_return=1), _request(_laptop(qty=-1)), _order()))

	def test_a_debit_note_is_not_derived(self):
		self.assertIsNone(_derive(_doc([_item()], is_debit_note=1), _request(_laptop(qty=1)), _order()))

	def test_another_currency_is_not_derived(self):
		self.assertIsNone(_derive(_doc([_item()], currency="EUR"), _request(_laptop(qty=1)), _order()))

	def test_a_line_with_no_sales_order_is_not_derived(self):
		self.assertIsNone(_derive(_doc([_item(so_detail=None)]), _request(_laptop(qty=1)), _order()))

	def test_an_order_that_does_not_load_is_not_derived(self):
		self.assertIsNone(_derive(_doc([_item()]), _request(_laptop(qty=1)), None))

	def test_shipping_on_lines_from_two_orders_is_not_derived(self):
		doc = _doc([_item(), frappe._dict(idx=2, so_detail="soi-1", against_sales_order="SO-2")])
		laptop_2 = {**_laptop(qty=1), "id": 2}
		self.assertIsNone(_derive(doc, _request(_laptop(qty=1), laptop_2, shipping=5), _order()))

	def test_foreign_rows_are_not_derived(self):
		with patch(f"{MOD}._has_foreign_rows", return_value=True):
			self.assertIsNone(derive_tax_data(_doc([_item()]), _request(_laptop(qty=1)), MagicMock()))


class TestSetSalesTaxDerives(UnitTestCase):
	"""set_sales_tax takes a derived answer in place of a call."""

	TJ = "taxjar_integration.taxjar_integration.taxjar_integration"

	def test_a_derived_answer_makes_no_call_and_records_its_source(self):
		from taxjar_integration.taxjar_integration.taxjar_integration import (
			set_sales_tax,
		)

		derived = SalesOrderDerivation(_doc([_item()]), _request(_laptop(qty=1)), MagicMock())
		derived.orders = {"SO-1": _order()}
		derived.matches = [(1, Decimal(1) / Decimal(3), _order().line("soi-1"))]
		tax_data = derived.tax_data()

		doc = MagicMock(company="Frappe Inc", items=[MagicMock()], taxes=[], doctype="Delivery Note",
			shipping_address_name="Addr", currency="USD", taxjar_derived_from=None)
		config = MagicMock(tax_account_head="Tax - FI", shipping_account_head="Ship - FI")
		with patch(f"{self.TJ}.company_scope", return_value=SimpleNamespace(calculates=True, config=config, reason=None)), \
			patch(f"{self.TJ}.get_tax_data", return_value={"to_country": "US", "line_items": []}), \
			patch(f"{self.TJ}.check_for_nexus", return_value=True), \
			patch(f"{self.TJ}.tax_fingerprint", return_value="fp"), \
			patch(f"{self.TJ}._can_keep_stored_tax", return_value=False), \
			patch(f"{MOD}.derive_tax_data", return_value=tax_data), \
			patch(f"{self.TJ}.validate_tax_request") as call, \
			patch(f"{self.TJ}._store_breakdown_data"), \
			patch(f"{self.TJ}._compute_product_taxable", return_value=("Yes", "")), \
			patch(f"{self.TJ}._recalculate_totals"), \
			patch(f"{self.TJ}._get_customer_exemption_type", return_value=None), \
			patch(f"{self.TJ}._has_transaction_exemption", return_value=False), \
			patch(f"{self.TJ}.capture_once"), \
			patch(f"{self.TJ}.log_taxjar_call") as log:
			set_sales_tax(doc, None)

		call.assert_not_called()
		doc.append.assert_called_once()
		self.assertEqual(doc.append.call_args.args[1]["tax_amount"], 8.88)
		self.assertEqual(doc.taxjar_derived_from, "SO-1")
		self.assertIn("derived", [c.kwargs.get("status") for c in log.call_args_list])
