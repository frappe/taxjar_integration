"""Tax for lines made from Sales Order lines, without a TaxJar call.

A Delivery Note or Sales Invoice line made from a Sales Order line has the same
item, price and destination as that line. TaxJar already priced the Sales Order,
and the order stores the answer per line and per jurisdiction. Scaled to the
amount this document carries, that answer is the one TaxJar would give.

Every rule here keeps that claim true. When one fails, the caller asks TaxJar,
so a document derives its tax only when the result matches a call.
"""

from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace

import frappe
from frappe.utils import flt

from taxjar_integration.taxjar_integration.taxjar_integration import (
	_classify_foreign_tax_rows,
	_stored_breakdown,
	get_tax_data,
	stored_tax_is_current,
	tax_request_hash,
)

# Payload keys that differ between a Sales Order and a part of it. Every other
# key - addresses, customer, exemption - must match for the answer to carry over.
_PART_KEYS = ("line_items", "shipping", "amount")

# A jurisdiction on a TaxJar line item and on the order breakdown:
# (taxable, line rate, line amount, order rate, order amount) attribute names.
_JURISDICTIONS = {
	"State": ("state_taxable_amount", "state_sales_tax_rate", "state_amount",
		"state_tax_rate", "state_tax_collectable"),
	"County": ("county_taxable_amount", "county_tax_rate", "county_amount",
		"county_tax_rate", "county_tax_collectable"),
	"City": ("city_taxable_amount", "city_tax_rate", "city_amount",
		"city_tax_rate", "city_tax_collectable"),
	"Special": ("special_district_taxable_amount", "special_tax_rate", "special_district_amount",
		"special_tax_rate", "special_district_tax_collectable"),
}


def derive_tax_data(doc, tax_dict, company_config):
	"""A TaxJar-shaped answer for doc, or None when TaxJar must be asked."""
	derivation = SalesOrderDerivation(doc, tax_dict, company_config)
	return derivation.tax_data() if derivation.applies() else None


class SalesOrderDerivation:
	"""Builds a document's tax from the Sales Orders its lines were made from."""

	def __init__(self, doc, tax_dict, company_config):
		self.doc = doc
		self.tax_dict = tax_dict
		self.config = company_config
		self.orders = {}
		self.matches = []

	def applies(self):
		return self._document_qualifies() and self._lines_match() and self._shipping_qualifies()

	def tax_data(self):
		lines = [_derive_line(idx, ratio, order_line) for idx, ratio, order_line in self.matches]
		shipping = self._shipping_part()
		# TaxJar rounds the total once, from the exact line and shipping tax.
		amount = float(_cents(sum(line.exact_tax for line in lines) + shipping["exact_tax"]))
		order = next(iter(self.orders.values()))
		taxable = sum(line.taxable_amount for line in lines)
		if order.freight_taxable:
			taxable += flt(self.tax_dict.get("shipping"))

		return SimpleNamespace(
			amount_to_collect=amount,
			rate=order.rate,
			taxable_amount=flt(taxable, 2),
			freight_taxable=order.freight_taxable,
			tax_source=order.tax_source,
			jurisdictions=order.jurisdictions,
			breakdown=_order_breakdown(lines, shipping["by_jurisdiction"], amount),
			derived_from=sorted(self.orders),
		)

	def _document_qualifies(self):
		doc = self.doc
		if doc.get("is_return") or doc.get("is_debit_note"):
			return False
		if (doc.get("currency") or "USD") != "USD":
			return False
		return not _has_foreign_rows(doc, self.config)

	def _lines_match(self):
		lines_by_id = {line.get("id"): line for line in self.tax_dict.get("line_items") or []}
		for item in self.doc.items:
			order = self._order(item.get("against_sales_order") or item.get("sales_order"))
			order_line = order.line(item.get("so_detail")) if order else None
			line = lines_by_id.get(item.idx)
			ratio = _ratio(line, order_line["payload"]) if (line and order_line) else None
			if ratio is None:
				return False
			self.matches.append((item.idx, ratio, order_line))
		return bool(self.matches)

	def _order(self, name):
		if not name:
			return None
		if name not in self.orders:
			self.orders[name] = _Order.load(name, self.doc, self.tax_dict, self.config)
		return self.orders[name]

	def _shipping_qualifies(self):
		if not flt(self.tax_dict.get("shipping")):
			return True
		# Shipping is one amount per order, so it splits only against one order.
		if len(self.orders) != 1:
			return False
		return next(iter(self.orders.values())).shipping_scales()

	def _shipping_part(self):
		shipping = flt(self.tax_dict.get("shipping"))
		if not shipping:
			return {"exact_tax": Decimal(0), "by_jurisdiction": {}}
		return next(iter(self.orders.values())).shipping_part(shipping)


class _Order:
	"""A submitted Sales Order whose stored TaxJar answer still holds today."""

	@classmethod
	def load(cls, name, doc, tax_dict, config):
		order = frappe.get_doc("Sales Order", name)
		if order.docstatus != 1 or order.company != doc.company:
			return None
		if (order.get("currency") or "USD") != "USD" or not order.get("taxjar_has_nexus"):
			return None
		if _has_foreign_rows(order, config):
			return None

		breakdown = _stored_breakdown(order)
		order_dict = _request_for(order)
		if not breakdown or not order_dict:
			return None
		# The order's answer must still be what TaxJar would say: the same request
		# today, this month, and the row not edited by hand. An order priced
		# before the request hash existed has none, and is not derived from.
		stored_hash = order.get("taxjar_request_hash")
		if not stored_hash or stored_hash != tax_request_hash(order_dict, order.company):
			return None
		if not stored_tax_is_current(order, config):
			return None
		if _basis(order_dict) != _basis(tax_dict):
			return None

		instance = cls(order, order_dict, breakdown)
		return instance if instance.is_self_consistent() else None

	def __init__(self, order, order_dict, breakdown):
		self.order = order
		self.request = order_dict
		self.breakdown = breakdown
		self.rate = flt(breakdown["totals"].get("rate"))
		self.freight_taxable = bool(order.get("taxjar_freight_taxable"))
		self.tax_source = order.get("taxjar_tax_source") or ""
		names = {row["jurisdiction"]: row.get("name") for row in breakdown.get("transaction") or []}
		self.jurisdictions = SimpleNamespace(
			state=names.get("State"), county=names.get("County"), city=names.get("City"))
		self._payload_by_idx = {line.get("id"): line for line in order_dict["line_items"]}
		self._answer_by_id = {str(line["id"]): line for line in breakdown.get("line_items") or []}

	def line(self, so_detail):
		"""The request and the answer for one order line, by its row name."""
		item = next((row for row in self.order.items if row.name == so_detail), None)
		if not item or item.idx not in self._payload_by_idx:
			return None
		answer = self._answer_by_id.get(str(item.idx), {"tax_collectable": 0, "taxable_amount": 0, "breakdown": []})
		return {"payload": self._payload_by_idx[item.idx], "answer": answer}

	def is_self_consistent(self):
		"""Whether this module's math gives back the order's own stored answer.

		A rule this module does not model - a cap, a threshold on the order - shows
		up here as a difference, and then no line is derived from this order.
		"""
		exact_tax = Decimal(0)
		for answer in self._answer_by_id.values():
			if any(row["jurisdiction"] not in _JURISDICTIONS for row in answer.get("breakdown") or []):
				return False
			line = _derive_line(0, Decimal(1), {"answer": answer})
			if abs(line.tax_collectable - flt(answer["tax_collectable"])) >= 0.005:
				return False
			exact_tax += line.exact_tax
		exact_tax += _decimal(self.request.get("shipping")) * self.shipping_rate()
		return abs(float(_cents(exact_tax)) - flt(self.breakdown["totals"].get("amount_to_collect"))) < 0.005

	def shipping_rate(self):
		"""The rate TaxJar applied to this order's shipping: none, or the full rate."""
		if not self.freight_taxable:
			return Decimal(0)
		return sum((_decimal(row["rate"]) for row in self.breakdown.get("transaction") or []), Decimal(0))

	def shipping_scales(self):
		"""Whether the shipping on a part of this order is taxed at shipping_rate().

		Freight TaxJar does not tax stays untaxed on any part. Taxed freight is taxed
		at the full rate only while every line is fully taxed: some states tax it
		in proportion to the taxable goods.
		"""
		if not self.freight_taxable:
			return True
		for payload in self.request["line_items"]:
			answer = self._answer_by_id.get(str(payload.get("id")), {})
			if abs(flt(answer.get("taxable_amount")) - _line_amount(payload)) >= 0.01:
				return False
		return True

	def shipping_part(self, shipping):
		by_jurisdiction = {}
		if self.freight_taxable:
			by_jurisdiction = {
				row["jurisdiction"]: float(_cents(_decimal(shipping) * _decimal(row["rate"])))
				for row in self.breakdown.get("transaction") or []
			}
		return {"exact_tax": _decimal(shipping) * self.shipping_rate(), "by_jurisdiction": by_jurisdiction}


def _request_for(order):
	"""The TaxJar request the order would send today, or None if it cannot be built."""
	try:
		order_dict = get_tax_data(order)
	except frappe.ValidationError:
		return None
	for line in (order_dict or {}).get("line_items") or []:
		line.pop("sales_tax", None)
	return order_dict


def _basis(tax_dict):
	return {key: value for key, value in tax_dict.items() if key not in _PART_KEYS}


def _has_foreign_rows(doc, config):
	rows = _classify_foreign_tax_rows(doc, config)
	return bool(rows["synthetic_items"] or rows["item_discounts"])


def _ratio(line, order_line):
	"""This line's share of the order line, or None if they are not the same sale."""
	for key in ("product_tax_code", "product_identifier", "unit_price"):
		if line.get(key) != order_line.get(key):
			return None
	qty, order_qty = flt(line.get("quantity")), flt(order_line.get("quantity"))
	if qty <= 0 or order_qty <= 0:
		return None
	unit_discount = flt(line.get("discount")) / qty
	if abs(unit_discount - flt(order_line.get("discount")) / order_qty) >= 0.005:
		return None
	order_amount = _line_amount(order_line)
	if not order_amount:
		return None
	return _decimal(_line_amount(line)) / _decimal(order_amount)


def _line_amount(line):
	return flt(line.get("unit_price")) * flt(line.get("quantity")) - flt(line.get("discount"))


def _derive_line(idx, ratio, order_line):
	"""A TaxJar line item for idx: the order line's answer scaled by ratio.

	Exact decimals, rounded half up to the cent, as TaxJar rounds. flt() would
	round with the site's method, which can be banker's rounding.
	"""
	answer = order_line["answer"]
	line = SimpleNamespace(id=str(idx), taxable_amount=float(_cents(_decimal(answer["taxable_amount"]) * ratio)))
	exact_tax = Decimal(0)
	for row in answer.get("breakdown") or []:
		taxable_attr, rate_attr, amount_attr, _, _ = _JURISDICTIONS[row["jurisdiction"]]
		taxable = _cents(_decimal(row["taxable_amount"]) * ratio)
		rate = _decimal(row["rate"])
		setattr(line, taxable_attr, float(taxable))
		setattr(line, rate_attr, float(rate))
		setattr(line, amount_attr, float(_cents(taxable * rate)))
		exact_tax += taxable * rate
	line.exact_tax = exact_tax
	line.tax_collectable = float(_cents(exact_tax))
	return line


def _decimal(value):
	# Through str(), so 0.1 is 0.1 and not the binary float next to it.
	return Decimal(str(flt(value)))


def _cents(value):
	return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _order_breakdown(lines, shipping_by_jurisdiction, amount):
	"""The order-level breakdown: each jurisdiction summed over the lines and shipping.

	Rounding each part can leave the parts a cent off the total. The cent goes to
	the largest jurisdiction, so the breakdown adds up to the tax row.
	"""
	breakdown = SimpleNamespace(line_items=lines)
	totals = {}
	for label, (taxable_attr, line_rate, line_amount, order_rate, order_amount) in _JURISDICTIONS.items():
		amounts = [flt(getattr(line, line_amount, 0)) for line in lines]
		tax = sum(amounts) + flt(shipping_by_jurisdiction.get(label))
		if not tax and not any(getattr(line, line_rate, 0) for line in lines):
			continue
		setattr(breakdown, taxable_attr, flt(sum(flt(getattr(line, taxable_attr, 0)) for line in lines), 2))
		setattr(breakdown, order_rate, next((getattr(line, line_rate) for line in lines if getattr(line, line_rate, 0)), 0))
		totals[order_amount] = flt(tax, 2)

	if totals:
		largest = max(totals, key=totals.get)
		totals[largest] = flt(totals[largest] + amount - sum(totals.values()), 2)
	for attr, value in totals.items():
		setattr(breakdown, attr, value)
	return breakdown
