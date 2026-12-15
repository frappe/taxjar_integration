"""Sales tax that an integration calculated, and how this app keeps it correct.

An integration (Shopify, Amazon, Unicommerce, any app that imports sales) writes
the marketplace's tax on the document and sets ``taxjar_tax_handling`` on the
first document of the sale. From then on, this app does not calculate tax for
that sale. It keeps the rows as the integration wrote them, and it files them
to TaxJar only when the value says so.

The value follows the sale: Quotation to Sales Order to Delivery Note to Sales
Invoice, and an invoice to its credit note. The parent document always wins
(see resolve_tax_handling), so a child cannot contradict the sale it came from.

Every other module asks this one through ``get_tax_handling(doc)``. Nothing
else reads the field.
"""

from dataclasses import dataclass, field

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

TAX_HANDLING_FIELD = "taxjar_tax_handling"
PLATFORM_FIELD = "taxjar_tax_handling_platform"

# The stored values are a public contract: integrations write these strings.
CALCULATED_ELSEWHERE = "Calculated Elsewhere, Filed by ERPNext"
CALCULATED_AND_FILED_ELSEWHERE = "Calculated and Filed Elsewhere"
TAX_HANDLING_VALUES = (CALCULATED_ELSEWHERE, CALCULATED_AND_FILED_ELSEWHERE)

HANDLING_DOCTYPES = ("Quotation", "Sales Order", "Delivery Note", "Sales Invoice")

# The name used in messages when the integration gave no platform.
UNNAMED_PLATFORM = "External Integration"

CONFLICT_ORDERS = "orders"
CONFLICT_ITEMS = "items"


@dataclass
class TaxHandling:
	"""The resolved handling of one document."""

	value: str = ""
	platform: str = ""
	# The documents the value came from. Empty when the document holds its own.
	parents: list = field(default_factory=list)
	# Set when the parents disagree, or when some items have a parent with a
	# value and other items have none. See validate_tax_handling_consistency.
	conflict: str | None = None
	conflict_detail: dict = field(default_factory=dict)

	@property
	def external(self) -> bool:
		return self.value in TAX_HANDLING_VALUES

	@property
	def files_to_taxjar(self) -> bool:
		return self.value == CALCULATED_ELSEWHERE

	@property
	def filed_elsewhere(self) -> bool:
		return self.value == CALCULATED_AND_FILED_ELSEWHERE

	@property
	def platform_label(self) -> str:
		return self.platform or UNNAMED_PLATFORM


def has_tax_handling_field(doc) -> bool:
	# "is True", not truthiness: a mocked document answers every has_field
	# with a truthy mock, and must read as native.
	meta = getattr(doc, "meta", None)
	return meta is not None and meta.has_field(TAX_HANDLING_FIELD) is True


def get_tax_handling(doc) -> TaxHandling:
	"""The handling this document follows.

	Reads the stored value once ``apply_tax_handling`` has run (every save
	does), so the hooks after it pay no query. For a document that was never
	saved through that hook, it resolves the value the same way.
	"""
	if not has_tax_handling_field(doc):
		return TaxHandling()
	flags = getattr(doc, "flags", None)
	cached = flags.get("taxjar_tax_handling") if flags is not None else None
	if isinstance(cached, TaxHandling):
		return cached
	return resolve_tax_handling(doc)


# --------------------------------------------------------------------------
# Resolution: the parent wins
# --------------------------------------------------------------------------


def _parent_links(doc):
	"""(doctype, [(child row, parent name)]) for the documents this one came from.

	Only links ERPNext itself writes. A row with no link has parent None.
	"""
	if cint(doc.get("is_return")) and doc.get("return_against"):
		return doc.doctype, [(None, doc.return_against)]

	items = doc.get("items") or []
	if doc.doctype == "Sales Invoice":
		rows = []
		for item in items:
			if item.get("sales_order"):
				rows.append((item, ("Sales Order", item.sales_order)))
			elif item.get("delivery_note"):
				rows.append((item, ("Delivery Note", item.delivery_note)))
			else:
				rows.append((item, None))
		return None, rows
	if doc.doctype == "Delivery Note":
		return "Sales Order", [(item, item.get("against_sales_order") or None) for item in items]
	if doc.doctype == "Sales Order":
		return "Quotation", [
			(item, item.get("prevdoc_docname") if item.get("prevdoc_doctype", "Quotation") == "Quotation" else None)
			for item in items
		]
	return None, []


def _read_parent(doctype, name):
	row = frappe.db.get_value(doctype, name, [TAX_HANDLING_FIELD, PLATFORM_FIELD], as_dict=True)
	if not row:
		return None
	return (row.get(TAX_HANDLING_FIELD) or ""), (row.get(PLATFORM_FIELD) or "")


def resolve_tax_handling(doc) -> TaxHandling:
	"""Work out the handling of a document from its parents, else its own value.

	Order: the original of a return, then the orders (or delivery notes, or
	quotation) on the items, then the document's own value. When a parent
	exists its value wins, even an empty one: a credit note of a native invoice
	is native, and a Delivery Note of an imported order is imported.
	"""
	own = TaxHandling(
		value=(doc.get(TAX_HANDLING_FIELD) or ""),
		platform=(doc.get(PLATFORM_FIELD) or "").strip(),
	)
	default_doctype, links = _parent_links(doc)
	if not links:
		return own

	parents = {}
	linked, unlinked = [], []
	for item, link in links:
		if not link:
			unlinked.append(item)
			continue
		key = link if isinstance(link, tuple) else (default_doctype, link)
		if key not in parents:
			parents[key] = _read_parent(*key)
		linked.append((item, key))

	known = {key: value for key, value in parents.items() if value is not None}
	if not known:
		return own

	values = {value for value, _platform in known.values()}
	first_key = next(iter(known))
	result = TaxHandling(parents=[name for _doctype, name in known])

	external_values = [value for value in values if value]
	if len(values) > 1:
		result.conflict = CONFLICT_ORDERS
		result.conflict_detail = {
			"parents": [
				{"doctype": key[0], "name": key[1], "value": value, "platform": platform}
				for key, (value, platform) in known.items()
			]
		}
		# Keep imported tax out of TaxJar's hands while the draft waits to be
		# split: the first external value stands until the user fixes it.
		pick = next((key for key, (value, _p) in known.items() if value), first_key)
	else:
		pick = first_key

	result.value, result.platform = known[pick]
	if unlinked and external_values and not result.conflict:
		result.conflict = CONFLICT_ITEMS
		result.conflict_detail = {
			"parents": [{"doctype": key[0], "name": key[1], "value": value, "platform": platform}
				for key, (value, platform) in known.items()],
			"unlinked_items": [item.get("item_name") or item.get("item_code") for item in unlinked if item],
		}
	if result.conflict:
		result.conflict_detail["groups"] = _conflict_groups(linked, unlinked, known)
	return result


def _conflict_groups(linked, unlinked, known):
	"""The item rows of a mixed document, grouped by where their tax comes from.

	The form shows each group, and the user keeps one of them: the rows of the
	other groups go to their own invoice.
	"""
	groups = []
	for key, (value, platform) in known.items():
		rows = [item for item, item_key in linked if item_key == key]
		groups.append({
			"doctype": key[0], "name": key[1], "value": value, "platform": platform,
			"rows": [item.get("name") for item in rows],
			"items": [item.get("item_name") or item.get("item_code") for item in rows],
		})
	if unlinked:
		groups.append({
			"doctype": None, "name": None, "value": "", "platform": "",
			"rows": [item.get("name") for item in unlinked],
			"items": [item.get("item_name") or item.get("item_code") for item in unlinked],
		})
	return groups
	return result


# --------------------------------------------------------------------------
# before_validate: write the resolved value, and decide who may change it
# --------------------------------------------------------------------------


def _may_set_tax_handling(doc) -> bool:
	if doc.flags.get("ignore_permissions"):
		return True
	user = frappe.session.user
	if user == "Administrator":
		return True
	return "System Manager" in frappe.get_roles(user)


def apply_tax_handling(doc, method=None):
	"""before_validate on Quotation, Sales Order, Delivery Note and Sales Invoice.

	Runs before every validate hook - ours, ERPNext's and other apps' - so all
	of them see the value. Three jobs:

	1. A document with a parent takes the parent's value (D12).
	2. A saved document's own value changes only for Administrator, a System
	   Manager, or a save with ignore_permissions (D9). The form shows the
	   field read-only, so this only stops a direct API write. A new document
	   keeps what it was created with: that covers integrations, duplicates and
	   amendments.
	3. When a System Manager moves an existing document from empty to a value,
	   TaxJar's own row is removed, so it cannot pass for imported tax (E43).
	"""
	if not has_tax_handling_field(doc):
		return

	handling = resolve_tax_handling(doc)
	previous = None if doc.is_new() else _stored_value(doc)

	if not handling.parents and previous is not None and handling.value != previous[0]:
		if not _may_set_tax_handling(doc):
			frappe.logger("taxjar").info(
				f"Tax Handling change on {doc.doctype} {doc.name} by {frappe.session.user} was reverted"
			)
			handling.value, handling.platform = previous

	if handling.value not in ("", *TAX_HANDLING_VALUES):
		frappe.throw(
			_("Tax Handling must be empty, {0} or {1}.").format(
				frappe.bold(CALCULATED_ELSEWHERE), frappe.bold(CALCULATED_AND_FILED_ELSEWHERE)
			),
			title=_("Unknown Tax Handling"),
		)

	doc.set(TAX_HANDLING_FIELD, handling.value)
	doc.set(PLATFORM_FIELD, handling.platform if handling.value else "")
	doc.flags.taxjar_tax_handling = handling

	became_external = previous is not None and not previous[0] and handling.external
	if became_external:
		_remove_own_taxjar_rows(doc)


def _stored_value(doc):
	row = frappe.db.get_value(doc.doctype, doc.name, [TAX_HANDLING_FIELD, PLATFORM_FIELD], as_dict=True)
	if not row:
		return None
	return (row.get(TAX_HANDLING_FIELD) or ""), (row.get(PLATFORM_FIELD) or "")


def _remove_own_taxjar_rows(doc):
	"""Drop the row TaxJar wrote, identified by account and by our description."""
	from taxjar_integration.taxjar_integration.taxjar_integration import (
		TAXJAR_ROW_DESCRIPTION,
		get_company_config,
	)

	config = get_company_config(doc.company)
	if not config:
		return
	doc.taxes = [
		tax for tax in (doc.taxes or [])
		if not (tax.account_head == config.tax_account_head and tax.description == TAXJAR_ROW_DESCRIPTION)
	]
	for index, tax in enumerate(doc.taxes, start=1):
		tax.idx = index


def validate_tax_handling_consistency(doc, method=None):
	"""before_submit on Sales Invoice and Delivery Note: one handling per document.

	An automatic choice is wrong either way: imported tax would be calculated
	again, or an added item would go untaxed. So the user splits the document.
	The form offers the fix in its own dialog before the submit reaches here;
	this check is for every other route, such as the API.
	"""
	handling = get_tax_handling(doc)
	if handling.conflict == CONFLICT_ORDERS:
		lines = [
			_("{0}: tax calculated by {1}.").format(
				frappe.bold(parent["name"]), describe_calculator(parent["value"], parent["platform"])
			)
			for parent in handling.conflict_detail.get("parents", [])
		]
		frappe.throw(
			_("The orders on this {0} had their tax calculated by different systems, so one "
			  "document cannot file them correctly.").format(_(doc.doctype))
			+ "<br><br>" + "<br>".join(lines) + "<br><br>"
			+ _("Keep the items of one order here, and bill the other order on its own {0}.").format(_(doc.doctype)),
			title=_("Orders Need Separate Documents"),
		)
	if handling.conflict == CONFLICT_ITEMS:
		parent = (handling.conflict_detail.get("parents") or [{}])[0]
		items = ", ".join(frappe.bold(name) for name in handling.conflict_detail.get("unlinked_items", []) if name)
		frappe.throw(
			_("{0} calculated the tax of {1}. {2} is not part of that order, so TaxJar must "
			  "calculate its tax. One document cannot do both.").format(
				handling.platform_label, frappe.bold(parent.get("name", "")), items
			)
			+ "<br><br>"
			+ _("Remove {0} from this {1}, and bill it on its own {1}.").format(items, _(doc.doctype)),
			title=_("Items Need Separate Documents"),
		)


def describe_calculator(value, platform):
	if value in TAX_HANDLING_VALUES:
		return platform or _(UNNAMED_PLATFORM)
	return "TaxJar"


# --------------------------------------------------------------------------
# The calculation guard (called first in set_sales_tax)
# --------------------------------------------------------------------------

_STATUS_FIELDS_TO_CLEAR = (
	"taxjar_nexus_reason", "taxjar_customer_taxable_reason", "taxjar_product_taxable",
	"taxjar_product_taxable_reason", "taxjar_ship_from", "taxjar_ship_to", "taxjar_tax_source",
)


def skip_calculation_for_external_tax(doc) -> bool:
	"""True when the integration owns this document's tax.

	Clears what TaxJar stored, so no card, breakdown or print shows a stale
	TaxJar answer. Never touches a tax row and never logs: an import must not
	write a log row on every save.
	"""
	handling = get_tax_handling(doc)
	if not handling.external:
		return False

	from taxjar_integration.taxjar_integration.taxjar_integration import (
		_clear_breakdown_data,
		get_company_config,
	)

	# A company with no TaxJar setup gets no trace of the app (D13).
	if get_company_config(doc.company):
		_clear_breakdown_data(doc)
		for fieldname in _STATUS_FIELDS_TO_CLEAR:
			if doc.meta.has_field(fieldname):
				doc.set(fieldname, "" if fieldname != "taxjar_product_taxable" else None)
		for fieldname in ("taxjar_has_nexus", "taxjar_customer_taxable"):
			if doc.meta.has_field(fieldname):
				doc.set(fieldname, 0)
	return True


# --------------------------------------------------------------------------
# Filing: which rows are what
# --------------------------------------------------------------------------


class FilingHold(Exception):
	"""The filing cannot be built correctly until a user fixes the data.

	Not retried by the cron: nothing changes until someone acts. ``action``
	names the record to open.
	"""

	def __init__(self, message, action=None):
		super().__init__(message)
		self.message = message
		self.action = action or {}


@dataclass
class ImportedRows:
	sales_tax: float = 0.0
	shipping: float = 0.0
	fees: list = field(default_factory=list)
	negative_total: float = 0.0


def _account_type(account):
	return frappe.get_cached_value("Account", account, "account_type") or ""


def classify_imported_rows(doc, company_config) -> ImportedRows:
	"""Sort the integration's rows into tax, shipping, fees and discounts (D3).

	- account of type Tax, or the company's TaxJar tax account: sales tax
	- the company's shipping account: shipping
	- a positive row on an account of another type: a fee, filed as a line item
	- a negative row: a marketplace fee to the seller, not sent to TaxJar
	- a positive row on an account with no type: no guess. The filing is held
	  until someone sets the account type, because a wrong guess files the
	  wrong tax or the wrong taxable amount.
	"""
	result = ImportedRows()
	for row in doc.get("taxes") or []:
		amount = flt(row.get("tax_amount"))
		if not amount:
			continue
		account = row.get("account_head")
		if account == company_config.tax_account_head or _account_type(account) == "Tax":
			result.sales_tax += amount
		elif account == company_config.shipping_account_head:
			result.shipping += amount
		elif amount < 0:
			result.negative_total += -amount
		elif _account_type(account):
			result.fees.append(row)
		else:
			raise FilingHold(
				_('"{0}" has no Account Type, so TaxJar does not know what this charge is. Please set its Account Type, then sync again.').format(
					account
				),
				action={"doctype": "Account", "name": account},
			)
	return result


# --------------------------------------------------------------------------
# Filing: how much imported tax this invoice files (D15)
# --------------------------------------------------------------------------


def _tax_on_rows(doc, company_config):
	return classify_imported_rows(doc, company_config).sales_tax


def _order_item_tax_shares(order, company_config):
	"""{order item name: imported tax on that item} for one Sales Order.

	From ERPNext's item_wise_tax_details for the tax rows, when it holds them.
	Else spread by net amount: ERPNext writes no detail rows for a tax row with
	dont_recompute_tax, so the spread is the common case.
	"""
	tax_rows = {
		row.name for row in (order.get("taxes") or [])
		if row.account_head == company_config.tax_account_head or _account_type(row.account_head) == "Tax"
	}
	total = _tax_on_rows(order, company_config)
	shares = {}
	for detail in order.get("item_wise_tax_details") or []:
		if detail.get("tax_row") in tax_rows:
			shares[detail.item_row] = shares.get(detail.item_row, 0.0) + flt(detail.amount)

	if shares and abs(sum(shares.values()) - total) < 0.01:
		return shares

	net = sum(flt(item.net_amount) for item in order.items)
	if not net:
		return {}
	return {item.name: total * flt(item.net_amount) / net for item in order.items}


def _filed_tax_for_order(order_name, exclude_invoice):
	"""Imported tax already filed by other invoices of the same order."""
	rows = frappe.db.sql(
		"""
		select distinct si.name, si.taxjar_filed_sales_tax
		from `tabSales Invoice` si
		join `tabSales Invoice Item` sii on sii.parent = si.name
		where sii.sales_order = %s and si.docstatus = 1 and si.is_return = 0
			and si.name != %s and si.taxjar_tax_handling = %s
		""",
		(order_name, exclude_invoice, CALCULATED_ELSEWHERE),
		as_dict=True,
	)
	return sum(flt(row.taxjar_filed_sales_tax) for row in rows)


@dataclass
class FiledTax:
	amount: float
	booked: float
	order_tax: float = 0.0
	orders: list = field(default_factory=list)

	@property
	def is_partial(self) -> bool:
		return abs(self.amount - self.booked) >= 0.005


def imported_tax_to_file(doc, company_config) -> FiledTax:
	"""The imported tax this invoice files, in document currency.

	ERPNext copies an "Actual" tax row in full to every partial invoice, so two
	invoices of one order each carry the order's whole tax. Filing the rows as
	they stand files the tax two times. So, for each order on the invoice:

	- its share is the imported tax on the order items this invoice bills, by
	  the billed quantity;
	- the invoice that bills the last of the order takes what is left;
	- never more than the order's tax minus what other invoices already filed,
	  and never more than the invoice's own rows.

	An invoice with no order files its own rows.
	"""
	booked = _tax_on_rows(doc, company_config)
	order_names = sorted({item.sales_order for item in doc.items if item.get("sales_order")})
	if not order_names:
		return FiledTax(amount=booked, booked=booked)

	total_share = 0.0
	total_order_tax = 0.0
	for order_name in order_names:
		order = frappe.get_doc("Sales Order", order_name)
		order_tax = _tax_on_rows(order, company_config)
		total_order_tax += order_tax
		remaining = max(order_tax - _filed_tax_for_order(order_name, doc.name), 0.0)
		shares = _order_item_tax_shares(order, company_config)
		order_qty = {item.name: flt(item.qty) for item in order.items}

		share = 0.0
		for item in doc.items:
			if item.get("sales_order") != order_name or not item.get("so_detail"):
				continue
			qty = order_qty.get(item.so_detail)
			if qty:
				share += shares.get(item.so_detail, 0.0) * flt(item.qty) / qty

		if _bills_rest_of_order(doc, order):
			share = remaining
		total_share += min(share, remaining)

	return FiledTax(
		amount=flt(min(booked, total_share), 2),
		booked=booked,
		order_tax=total_order_tax,
		orders=order_names,
	)


def _bills_rest_of_order(doc, order):
	"""Whether this invoice bills everything of the order that is not yet billed."""
	billed_here = {}
	for item in doc.items:
		if item.get("sales_order") == order.name and item.get("so_detail"):
			billed_here[item.so_detail] = billed_here.get(item.so_detail, 0.0) + flt(item.qty)
	for item in order.items:
		already = flt(item.billed_amt) / flt(item.rate) if flt(item.rate) else 0.0
		if doc.docstatus == 1:
			# on_submit has already counted this invoice in billed_amt.
			already -= billed_here.get(item.name, 0.0)
		if already + billed_here.get(item.name, 0.0) < flt(item.qty) - 1e-6:
			return False
	return True


def spread_tax_over_lines(line_items, total):
	"""Line sales_tax that adds up to ``total``, spread by each line's amount."""
	amounts = [
		max(flt(li.get("unit_price")) * flt(li.get("quantity")) - flt(li.get("discount", 0)), 0.0)
		if flt(li.get("quantity")) >= 0
		else min(flt(li.get("unit_price")) * flt(li.get("quantity")) - flt(li.get("discount", 0)), 0.0)
		for li in line_items
	]
	base = sum(abs(a) for a in amounts)
	if not line_items:
		return
	if not base:
		for li in line_items:
			li["sales_tax"] = 0.0
		line_items[0]["sales_tax"] = flt(total, 2)
		return
	running = 0.0
	for index, (li, amount) in enumerate(zip(line_items, amounts)):
		if index == len(line_items) - 1:
			li["sales_tax"] = flt(total - running, 2)
		else:
			li["sales_tax"] = flt(total * abs(amount) / base, 2)
			running += li["sales_tax"]


# --------------------------------------------------------------------------
# Filing: destination, date and refunds
# --------------------------------------------------------------------------


def destination_address_name(doc):
	"""Where a "Calculated Elsewhere" sale is filed to (D2).

	The document's shipping address, then its billing address, then the
	customer's address only when the customer has exactly one. A guessed address files tax in the
	wrong state, so there is no further guess.
	"""
	if doc.get("shipping_address_name"):
		return doc.shipping_address_name
	if doc.get("customer_address"):
		return doc.customer_address
	names = customer_address_names(doc.get("customer"))
	return names[0] if len(names) == 1 else None


def customer_address_names(customer):
	"""The enabled addresses of a customer."""
	if not customer:
		return []
	names = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Customer", "link_name": customer, "parenttype": "Address"},
		pluck="parent",
	)
	return sorted(name for name in set(names) if not cint(frappe.db.get_value("Address", name, "disabled")))


def no_destination_hold(doc):
	"""No address. A submitted invoice cannot take an address, so the
	form asks for one and amends the invoice with it (amend_with_address)."""
	customer = doc.get("customer") or ""
	label = doc.get("customer_name") or customer
	if customer_address_names(customer):
		message = _(
			"This invoice has no address, please select one of the addresses of {0}."
		).format(label)
	else:
		message = _("This invoice has no address, please add an address to {0}.").format(label)
	return FilingHold(message, action={"doctype": "Customer", "name": customer})


def incomplete_address_hold(address):
	"""An address with no country, state or ZIP Code that TaxJar can file to.
	Amazon creates its addresses with no country."""
	return FilingHold(
		_('The address "{0}" has no Country, State or ZIP Code that TaxJar can file to. Complete the address, then sync again.').format(
			address
		),
		action={"doctype": "Address", "name": address},
	)


def transaction_date(doc):
	"""The date of the sale for TaxJar (D22): the source order's date for an
	order invoice, so facilitator rules and rate dates follow the real sale."""
	if not cint(doc.get("is_return")):
		orders = {item.sales_order for item in doc.items if item.get("sales_order")}
		if len(orders) == 1:
			date = frappe.db.get_value("Sales Order", orders.pop(), "transaction_date")
			if date:
				return str(getdate(date))
	return str(doc.posting_date)


def find_original_invoice(doc):
	"""The original of a "Calculated Elsewhere" credit note (D16).

	``return_against`` when it is set. Otherwise the one submitted invoice
	that bills the same Sales Orders, when there is exactly one.
	"""
	if doc.get("return_against"):
		return doc.return_against
	orders = sorted({item.sales_order for item in doc.items if item.get("sales_order")})
	if not orders:
		return None
	names = frappe.db.sql_list(
		"""
		select distinct si.name from `tabSales Invoice` si
		join `tabSales Invoice Item` sii on sii.parent = si.name
		where sii.sales_order in %s and si.docstatus = 1 and si.is_return = 0
			and si.taxjar_tax_handling = %s
		""",
		(tuple(orders), CALCULATED_ELSEWHERE),
	)
	return names[0] if len(names) == 1 else None


def no_original_hold(doc):
	return FilingHold(
		_("This credit note names no original invoice, so TaxJar has no sale to file the refund "
		  "against. Set Return Against on {0}, then sync again.").format(doc.name),
		action={"doctype": doc.doctype, "name": doc.name},
	)


def waiting_message(original, original_status):
	if original_status == "Failed":
		return _("The original transaction {0} failed to sync with TaxJar, once it is synced the credit "
				 "note will automatically sync.").format(original)
	return _("The original transaction {0} is not synced with TaxJar yet, once it is synced the credit "
			 "note will automatically sync.").format(original)


def refund_tax_to_file(doc, original, company_config):
	"""The tax a "Calculated Elsewhere" refund files, in document currency (negative).

	ERPNext reverses an "Actual" row in full on a partial return. The refund
	files only the returned share of what the original invoice filed.
	"""
	booked = _tax_on_rows(doc, company_config)
	original_doc = frappe.get_doc("Sales Invoice", original)
	original_filed = flt(original_doc.get("taxjar_filed_sales_tax"))
	if not original_filed:
		original_filed = _tax_on_rows(original_doc, company_config)
	original_net = flt(original_doc.net_total)
	if not original_net:
		return booked
	share = original_filed * abs(flt(doc.net_total)) / original_net
	return -flt(min(abs(booked), share), 2)


def enqueue_waiting_refunds(invoice_name):
	"""After an original invoice syncs, send the refunds that waited for it (D17)."""
	# One read for every native invoice that syncs; the search only for an
	# imported one, the only kind whose refunds wait.
	if frappe.db.get_value("Sales Invoice", invoice_name, TAX_HANDLING_FIELD) != CALCULATED_ELSEWHERE:
		return
	waiting = frappe.get_all(
		"Sales Invoice",
		filters={
			"return_against": invoice_name, "docstatus": 1, "is_return": 1,
			"taxjar_sync_status": "Queued", TAX_HANDLING_FIELD: CALCULATED_ELSEWHERE,
		},
		pluck="name",
	)
	for name in waiting:
		frappe.enqueue(
			"taxjar_integration.taxjar_integration.taxjar_integration.sync_transaction_to_taxjar",
			invoice_name=name,
			queue="short",
			enqueue_after_commit=True,
			job_id=f"taxjar_transaction_create_{name}",
			deduplicate=True,
			now=frappe.flags.in_test,
		)


# --------------------------------------------------------------------------
# Desk: what the form shows
# --------------------------------------------------------------------------


@frappe.whitelist()
def get_tax_handling_summary(doctype: str, name: str):
	"""What the form needs to describe an imported document's tax.

	Read on the server, so a user who cannot read the source order still sees
	where the value came from, and the client never decides it.
	"""
	from taxjar_integration.taxjar_integration.access import require_permission
	from taxjar_integration.taxjar_integration.taxjar_integration import get_company_config

	if doctype not in HANDLING_DOCTYPES:
		return {}
	require_permission(doctype, "read", doc=name)
	doc = frappe.get_doc(doctype, name)
	handling = resolve_tax_handling(doc)
	summary = {
		"value": handling.value,
		"platform": handling.platform_label if handling.external else "",
		"parents": handling.parents,
		"conflict": handling.conflict,
		"conflict_detail": handling.conflict_detail,
	}
	config = get_company_config(doc.company)
	if (
		doctype == "Sales Invoice" and handling.files_to_taxjar and config
		and doc.docstatus == 1 and not cint(doc.is_return)
	):
		summary["filed"] = flt(doc.get("taxjar_filed_sales_tax"))
		try:
			summary["booked"] = _tax_on_rows(doc, config)
		except FilingHold:
			summary["booked"] = None
	return summary


IMPORTED_TAX_CATEGORY = "Ecommerce Integrations - Ignore"

# The Amazon importer of ecommerce_integrations sets neither that tax category
# nor dont_recompute_tax. It writes this custom field, on the Sales Order only.
AMAZON_ORDER_FIELD = "amazon_order_id"


def looks_imported(doc) -> bool:
	"""A hint, never a rule: signs that an integration made this document."""
	if doc.get("tax_category") == IMPORTED_TAX_CATEGORY:
		return True
	if any(cint(row.get("dont_recompute_tax")) for row in (doc.get("taxes") or [])):
		return True
	return _is_amazon_sale(doc)


def _is_amazon_sale(doc) -> bool:
	"""Whether this is an Amazon order, or a document that bills or delivers one."""
	if doc.doctype == "Sales Order":
		return bool(doc.get(AMAZON_ORDER_FIELD))

	link = {"Delivery Note": "against_sales_order", "Sales Invoice": "sales_order"}.get(doc.doctype)
	if not link or not frappe.get_meta("Sales Order").has_field(AMAZON_ORDER_FIELD):
		return False
	orders = sorted({item.get(link) for item in (doc.get("items") or []) if item.get(link)})
	if not orders:
		return False
	return bool(frappe.db.exists("Sales Order", {"name": ["in", orders], AMAZON_ORDER_FIELD: ["is", "set"]}))


def _imported_tax_row_names(doc):
	"""The rows of an imported document that are sales tax, for the print."""
	from taxjar_integration.taxjar_integration.taxjar_integration import get_company_config

	config = get_company_config(doc.company)
	tax_head = config.tax_account_head if config else None
	return [
		row.name for row in (doc.get("taxes") or [])
		if row.account_head == tax_head or _account_type(row.account_head) == "Tax"
	]


def print_context(doc):
	"""What the US Sales Tax print shows for an imported sale.

	The customer reads the print, so it says who calculated the tax, and the
	imported tax prints as the tax line - never as a charge, never as
	"Taxes are not applicable" or "Nexus not configured".
	"""
	handling = get_tax_handling(doc)
	if not handling.external:
		return {"tax_handling_line": None, "imported_tax_rows": []}
	if handling.filed_elsewhere:
		line = _("Sales tax calculated and collected by {0}").format(handling.platform_label)
	else:
		line = _("Sales tax calculated by {0}").format(handling.platform_label)
	return {"tax_handling_line": line, "imported_tax_rows": _imported_tax_row_names(doc)}


def onload_summary(doc):
	"""Facts the form shows about this sale's tax handling, set on load.

	- the conflict of a draft that mixes handling (the strip before the block)
	- the imported tax and its net total, for the tax at the imported rate
	- on a document with no value that looks imported and also carries a
	  TaxJar row: the amounts of the double tax (the safety-net strip)
	"""
	from taxjar_integration.taxjar_integration.taxjar_integration import (
		TAXJAR_ROW_DESCRIPTION,
		get_company_config,
	)

	handling = resolve_tax_handling(doc)
	summary = {
		"conflict": handling.conflict,
		"conflict_detail": handling.conflict_detail,
		"parents": handling.parents,
	}
	config = get_company_config(doc.company) if doc.get("company") else None
	if not config:
		return summary

	if not handling.external and looks_imported(doc):
		taxjar_amount = sum(
			flt(row.tax_amount) for row in (doc.get("taxes") or [])
			if row.account_head == config.tax_account_head and row.description == TAXJAR_ROW_DESCRIPTION
		)
		imported_amount = sum(
			flt(row.tax_amount) for row in (doc.get("taxes") or [])
			if flt(row.tax_amount) > 0 and not (
				row.account_head == config.tax_account_head and row.description == TAXJAR_ROW_DESCRIPTION
			) and row.account_head != config.shipping_account_head
		)
		summary["looks_imported"] = True
		if taxjar_amount and imported_amount:
			summary["double_tax"] = {"taxjar": taxjar_amount, "imported": imported_amount}
	return summary
