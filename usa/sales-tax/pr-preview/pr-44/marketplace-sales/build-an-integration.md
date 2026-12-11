> The contract for an app that imports sales into ERPNext: set Tax Handling on the first document, book tax on a Tax account, and the TaxJar app keeps the tax.

# Build an Integration

This page is for developers of apps that import marketplace sales into ERPNext, for example from Shopify, Amazon or Unicommerce. In every case on this page, the marketplace calculated the tax, and the site uses TaxJar for its sales tax. The page describes what the app must do so that the TaxJar app keeps the imported tax correct.

::: tip For Your Coding Agent
Give your agent the [AGENTS.md of the app](repo:AGENTS.md#build-an-integration). Its Build an Integration section has the same rules as this page, in a form for agents.
:::

## The Contract

1. **Set two fields on the first document of the sale, before `insert`.** Refer to [Which Document Gets the Value](#which-document-gets-the-value).
2. **Book sales tax on an account of type Tax.** Refer to [Tax Rows](#tax-rows).
3. **Give each sale a shipping address with a country, a state and a ZIP code.** Refer to [Address](#address).
4. **Save with `ignore_permissions`.** Refer to [Saving](#saving).
5. **Make one Sales Invoice for each imported order.**
6. **Set `is_return` and `return_against` on a refund.** Refer to [Credit Notes](#credit-notes).
7. **Import no TaxJar code and patch no TaxJar function.** Read only the two fields on this page.
8. **Add no row on the TaxJar tax account.** That row belongs to the TaxJar app.

## Fields

| Field | Type | Values |
|---|---|---|
| `taxjar_tax_handling` | Select | `""`, `Calculated Elsewhere, Filed by ERPNext`, `Calculated and Filed Elsewhere` |
| `taxjar_tax_handling_platform` | Data | The platform name, for example `Shopify`, `Amazon`, `eBay`, `Walmart`, `Etsy`, `TikTok Shop`, `Unicommerce`. Empty shows as "External Integration". |

The values are a fixed contract. Any other value stops the save with "Unknown Tax Handling". Use the platform names above when they fit, so that the filters and the counts group the same platform together.

A site without the TaxJar app has no such fields, so check for the field first:

```python
def set_tax_handling(doc, value, platform):
	if doc.meta.has_field("taxjar_tax_handling"):
		doc.taxjar_tax_handling = value
		doc.taxjar_tax_handling_platform = platform
```

## Which Value to Set

| The Marketplace | Value |
|---|---|
| Calculates the tax, but does not file it | `Calculated Elsewhere, Filed by ERPNext` |
| Calculates and files the tax (Amazon, eBay, Walmart, the Shopify Shop app) | `Calculated and Filed Elsewhere` |
| Is connected to TaxJar directly | `Calculated and Filed Elsewhere` |
| Owns some lines of the order, and the seller owns the others | Split the order: one Sales Order for each. If you cannot split it, use `Calculated Elsewhere, Filed by ERPNext` with only the seller's tax rows. |

The platforms give this fact for each order: Shopify `TaxLine.channelLiable`, Amazon `OrderItem.TaxCollection.Model`, eBay `lineItems[].ebayCollectAndRemitTaxes`. Walmart has no such field: decide by the ship-to state.

## Which Document Gets the Value

Set the value on the first document that your app makes. That is usually the Sales Order. For an app that makes the invoice directly, it is the Sales Invoice. A Quotation also takes the value.

The other documents take the value from the document that they come from, and the value of that document always wins:

| Document | Link That the App Reads |
|---|---|
| **Sales Order** | `items[].prevdoc_docname`, the Quotation |
| **Delivery Note** | `items[].against_sales_order` |
| **Sales Invoice** | `items[].sales_order`, else `items[].delivery_note` |
| **Credit note** | `return_against` |

The ERPNext mappers set these links. If your app builds the documents itself, set the links.

## Tax Rows

Write each charge of the marketplace as a row in **Sales Taxes and Charges**, with the charge type **Actual** and **Don't Recompute Tax** (`dont_recompute_tax`) set, so that ERPNext keeps your amount. The TaxJar app sorts each row by its account:

| Row | Sent to TaxJar As |
|---|---|
| **Account of type Tax** | The sales tax of the sale |
| **The company's shipping account in TaxJar Setup** | Shipping |
| **Positive amount, account with another Account Type** | One extra line item, for example gift wrap |
| **Negative amount** | Not sent. It is a marketplace fee to the seller. |
| **Positive amount, account with no Account Type** | Nothing. The filing is held until a user sets the Account Type. |

Put a customer discount on the item rate or in **Additional Discount**, not in a tax row.

ERPNext keeps no tax for each item on a row with **Don't Recompute Tax**. So the TaxJar app spreads the sales tax over the items by their net amount, for the line items in TaxJar and for the share of each partial invoice.

## Address

The TaxJar app files the sale to one address, in this order:

1. The shipping address (`shipping_address_name`)
2. The billing address (`customer_address`)
3. The customer's address, when the customer has exactly one

The address needs a country, a state and a ZIP code that TaxJar can file to. Set the shipping address on every sale. With no address, the filing is held, and a user must cancel and amend the invoice.

## Saving

Save with `ignore_permissions=True`. A new document keeps the value that it is created with, so set the value before `insert`.

On a saved document, only Administrator, a user with the System Manager role, or a save with `ignore_permissions` can change the value. For another user, the server keeps the old value without an error and writes a log line.

## Credit Notes

A refund is a Sales Invoice with `is_return` set and `return_against` set to the original invoice. It takes the value of the original invoice and files the returned share of what the original filed. Without `return_against`, the app looks for the one invoice of the same order. When it does not find exactly one, the filing is held.

## Example

```python
import frappe
from erpnext.selling.doctype.sales_order.mapper import make_sales_invoice


def import_order(order):
	so = frappe.get_doc({
		"doctype": "Sales Order",
		"company": order.company,
		"customer": order.customer,
		"transaction_date": order.date,
		"delivery_date": order.ship_by,
		"customer_address": order.billing_address,
		"shipping_address_name": order.shipping_address,
		"items": [
			{"item_code": line.sku, "qty": line.qty, "rate": line.price}
			for line in order.lines
		],
		"taxes": [
			{
				"charge_type": "Actual",
				"account_head": order.sales_tax_account,  # Account Type: Tax
				"description": "Sales tax",
				"tax_amount": order.tax,
				"dont_recompute_tax": 1,
			},
			{
				"charge_type": "Actual",
				"account_head": order.shipping_account,  # the shipping account in TaxJar Setup
				"description": "Shipping",
				"tax_amount": order.shipping,
				"dont_recompute_tax": 1,
			},
		],
	})
	if so.meta.has_field("taxjar_tax_handling"):
		so.taxjar_tax_handling = (
			"Calculated and Filed Elsewhere"
			if order.marketplace_files_tax
			else "Calculated Elsewhere, Filed by ERPNext"
		)
		so.taxjar_tax_handling_platform = "Shopify"
	so.insert(ignore_permissions=True)
	so.submit()

	# The mapper sets items[].sales_order, so the invoice takes the value.
	si = make_sales_invoice(so.name)
	si.insert(ignore_permissions=True)
	si.submit()
```

## What the TaxJar App Guarantees

- The tax rows stay as the integration wrote them, on every document of the sale. The app adds no TaxJar row and asks TaxJar nothing.
- The value follows the sale, from the Quotation to the credit note.
- Missing data does not stop the integration's submit. The filing is held with a message, and a user fixes it from the form.
- A partial invoice files only its share of the order's tax. The invoice that bills the rest of the order files what is left.
- `Calculated Elsewhere, Filed by ERPNext`: the invoice goes to **Queued**, then **Synced**, or **Failed** with a message. TaxJar gets the date of the Sales Order as the date of the sale. A cancel deletes the sale in TaxJar.
- `Calculated and Filed Elsewhere`: the invoice is **Excluded**. Nothing is sent to TaxJar, also on cancel.

## Errors That Stop a Submit

| Title | Cause | Fix |
|---|---|---|
| **Unknown Tax Handling** | The value is not one of the three values | Write the exact value. |
| **Orders Need Separate Documents** | One invoice bills orders with different values | Make one invoice for each order. |
| **Items Need Separate Documents** | An invoice of an imported order has an item that is not on the order | Bill the item on its own invoice. |

The messages that hold a filing, and their fixes, are in [Failed Syncs](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-44/marketplace-sales/transaction-sync#failed-syncs).

## Check Your Work

Use a test site with the TaxJar app in Sandbox mode.

1. Import one order with each value. On the **TaxJar** tab of each order, the **Tax Handling** card shows **Calculated By** and **Filed By**.
2. Check that the tax rows on the order, the Delivery Note and the invoice are the rows that you wrote.
3. Submit an invoice of `Calculated Elsewhere, Filed by ERPNext`, and wait for **Synced**. In the **TaxJar API Log**, check that the sales tax, the shipping and the line items match the order.
4. Submit an invoice of `Calculated and Filed Elsewhere`. Check that it is **Excluded** and that the API Log has no request for it.
5. Make a partial invoice and a credit note. Check that each files only its share.

An order without the value shows an orange strip on the form. Refer to [Unmarked Imported Sales](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-44/marketplace-sales/tax-computation#unmarked-imported-sales).
