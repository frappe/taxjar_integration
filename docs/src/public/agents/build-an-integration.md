# TaxJar for ERPNext: Build an Integration (for coding agents)

You are changing an app that imports sales into ERPNext from a marketplace, for example Shopify, Amazon, eBay, Walmart, Etsy, TikTok Shop or Unicommerce. The site also has the TaxJar app (`taxjar_integration`) installed. Follow this file so that the TaxJar app keeps the marketplace's tax and files it correctly.

In every case in this file, the marketplace calculated the tax, and the site uses TaxJar for its sales tax. The only question is who files the sale.

## Rules

1. Set `taxjar_tax_handling` and `taxjar_tax_handling_platform` on the first document of the sale, before `insert()`.
2. Book the sales tax on an account of type **Tax**.
3. Give each sale a shipping address with a country, a state and a ZIP code.
4. Save with `ignore_permissions=True`.
5. Make one Sales Invoice for each imported order.
6. Set `is_return=1` and `return_against` on a refund.
7. Do not import any module of `taxjar_integration`. Do not patch any of its functions. Read only the two fields in this file.
8. Do not add a tax row on the TaxJar tax account. That row belongs to the TaxJar app.

## The Two Fields

| Field | Type | Values |
|---|---|---|
| `taxjar_tax_handling` | Select | `""` (TaxJar calculates), `Calculated Elsewhere, Filed by ERPNext`, `Calculated and Filed Elsewhere` |
| `taxjar_tax_handling_platform` | Data | The platform name. Use one of `Shopify`, `Amazon`, `eBay`, `Walmart`, `Etsy`, `TikTok Shop`, `Unicommerce` when it fits, so that filters and counts group the same platform. Empty shows as "External Integration". |

The values are a fixed contract. Write the strings exactly as above. Any other value stops the save with "Unknown Tax Handling".

A site without the TaxJar app has no such fields. Check before you set them:

```python
def set_tax_handling(doc, value, platform):
	if doc.meta.has_field("taxjar_tax_handling"):
		doc.taxjar_tax_handling = value
		doc.taxjar_tax_handling_platform = platform
```

## Which Value to Set

| The marketplace | Value |
|---|---|
| Calculates the tax, and does not file it. The seller files it, through TaxJar. | `Calculated Elsewhere, Filed by ERPNext` |
| Calculates the tax and files it (a marketplace facilitator). | `Calculated and Filed Elsewhere` |
| Is connected to TaxJar directly, so TaxJar already imports its sales. | `Calculated and Filed Elsewhere`. Another value makes TaxJar receive each sale two times. |

Decide for each order. The platforms give the fact on the order:

- Shopify: `TaxLine.channelLiable`
- Amazon: `OrderItem.TaxCollection.Model`
- eBay: `lineItems[].ebayCollectAndRemitTaxes`
- Walmart: no such field. Decide by the ship-to state.

When some lines of one order are the marketplace's and some are the seller's, make one Sales Order for each part. If you cannot split the order, use `Calculated Elsewhere, Filed by ERPNext` with only the seller's tax rows.

## Which Document Gets the Value

Set the value on the first document that your app makes. That is usually the Sales Order. If your app makes the Sales Invoice directly, set it on the invoice. A Quotation also takes the value.

The other documents take the value from the document that they come from. The parent value always wins over a value on the child. The TaxJar app follows these links:

| Document | Link that the app reads |
|---|---|
| Sales Order | `items[].prevdoc_docname` (the Quotation) |
| Delivery Note | `items[].against_sales_order` |
| Sales Invoice | `items[].sales_order`, else `items[].delivery_note` |
| Credit note (Sales Invoice with `is_return=1`) | `return_against` |

The ERPNext mappers (`make_delivery_note`, `make_sales_invoice`, `make_sales_return`) set these links. If your app builds the documents itself, set the links.

## Tax Rows

Write the marketplace's charges in `taxes`. The TaxJar app sorts each row by its account:

| Row | What the TaxJar app does |
|---|---|
| Account of type **Tax** | Sales tax. It is filed to TaxJar as the sales tax of the sale. |
| The company's shipping account (TaxJar Setup, stored in `TaxJar Company Config.shipping_account_head`) | Shipping. |
| Positive amount, account with another Account Type (gift wrap, handling) | A charge to the customer. It is filed as one extra line item. |
| Negative amount | A marketplace fee to the seller. It is not sent to TaxJar. |
| Positive amount, account with no Account Type | The filing stops with a message until a user sets the Account Type. Do not use such an account. |

Write each row as `charge_type="Actual"` with the amount in `tax_amount`, and set `dont_recompute_tax=1`, so that ERPNext keeps your amount.

Put a customer discount on the item rate or in `discount_amount` (Additional Discount), not in a tax row.

ERPNext writes no tax for each item (`item_wise_tax_details`) for a row with `dont_recompute_tax`. So the TaxJar app spreads the sales tax over the items by their net amount, for the line items sent to TaxJar and for the share of each partial invoice.

ERPNext copies an "Actual" row in full to every partial invoice of an order. The TaxJar app files only each invoice's share, by the billed quantity. The invoice that bills the rest of the order files what is left. You do not need to change the rows on a partial invoice.

## Address

The TaxJar app files the sale to one address, in this order:

1. `shipping_address_name`
2. `customer_address`
3. The customer's address, when the customer has exactly one

The address needs `country`, `state` and `pincode` that TaxJar can file to. Set `shipping_address_name` on every sale. When the app finds no address, it holds the filing with a message, and a user must cancel and amend the invoice.

## Saving

Save with `ignore_permissions=True`. Only Administrator, a user with the System Manager role, or a save with `ignore_permissions` can change the value on a saved document. For other users, the server keeps the old value without an error, and it writes a log line.

A new document keeps the value that it was created with. Set the value before `insert()`, not after.

## Example

```python
import frappe


def import_order(order):
	so = frappe.get_doc({
		"doctype": "Sales Order",
		"company": "Nova Inc",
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
				"account_head": "Sales Tax Payable - NI",  # Account Type: Tax
				"description": "Sales tax collected by Shopify",
				"tax_amount": order.tax,
				"dont_recompute_tax": 1,
			},
			{
				"charge_type": "Actual",
				"account_head": "Shipping Charges - NI",  # the shipping account in TaxJar Setup
				"description": "Shipping",
				"tax_amount": order.shipping,
				"dont_recompute_tax": 1,
			},
		],
	})
	if so.meta.has_field("taxjar_tax_handling"):
		value = (
			"Calculated and Filed Elsewhere"
			if order.marketplace_remits_tax
			else "Calculated Elsewhere, Filed by ERPNext"
		)
		so.taxjar_tax_handling = value
		so.taxjar_tax_handling_platform = "Shopify"
	so.insert(ignore_permissions=True)
	so.submit()
	return so
```

Then make the invoice with the ERPNext mapper, so that `items[].sales_order` is set:

```python
from erpnext.selling.doctype.sales_order.mapper import make_sales_invoice

si = make_sales_invoice(so.name)
si.insert(ignore_permissions=True)
si.submit()
```

## What the TaxJar App Does

- It keeps your tax rows as you wrote them, on every document of the sale. It adds no TaxJar row and asks TaxJar nothing.
- It does not stop your submit because filing data is missing. It holds the filing, and a user fixes it from the form. Only the errors in the next section stop a submit.
- `Calculated Elsewhere, Filed by ERPNext`: on submit, the invoice's `taxjar_sync_status` goes from `Queued` to `Synced`, or to `Failed` with a message. The sale date sent to TaxJar is the Sales Order's `transaction_date`. A cancel deletes the sale in TaxJar.
- `Calculated and Filed Elsewhere`: the invoice is `Excluded`. Nothing is sent to TaxJar, also on cancel.
- A credit note files the returned share of what its original invoice filed. When the original is not in TaxJar yet, the credit note waits as `Queued` and syncs after the original.

## Errors That Stop a Submit

| Title | Cause | Fix in your app |
|---|---|---|
| Unknown Tax Handling | The value is not one of the three strings. | Write the exact string. |
| Orders Need Separate Documents | One invoice bills orders with different values. | Make one invoice for each order. |
| Items Need Separate Documents | An invoice of an imported order has an item that is not on the order. | Bill the extra item on its own invoice. |

## Messages That Hold a Filing

The submit goes through. The invoice shows `Failed`, and the message tells the user the fix.

| Message starts with | Cause | Prevent it in your app |
|---|---|---|
| "{account}" has no Account Type | A positive row on an account with no Account Type. | Use typed accounts. |
| The address "{address}" has no Country, State or ZIP Code | An incomplete address. | Write all three. |
| This invoice has no address | No address on the invoice, and the customer has none or more than one. | Set `shipping_address_name`. |
| This credit note names no original invoice | A refund without `return_against`, and no single invoice of the same order. | Set `return_against`. |

## Check Your Work

On a test site with the TaxJar app and a TaxJar sandbox key:

1. Import one order of each value. Open each Sales Order. The **TaxJar** tab shows the **Tax Handling** card with **Calculated By** and **Filed By**.
2. Check that the tax rows on the order, the Delivery Note and the invoice are the rows that you wrote.
3. Submit the invoice. For `Calculated Elsewhere, Filed by ERPNext`, wait for **Synced** in the **TaxJar Status** of the invoice. Open **TaxJar API Log** and read the request: `sales_tax`, `shipping` and the line items must match the order.
4. For `Calculated and Filed Elsewhere`, check that the status is **Excluded** and that the API Log has no request for the invoice.
5. Make a partial invoice and a credit note, and check that each files only its share.

An order without the value shows an orange strip on the form: "This transaction looks imported from an external integration that did not set its Tax Handling". When you see it, your app did not set the value.

## More

- Human docs: https://regional.frappe.io/usa/marketplace-sales/build-an-integration
- How users see imported sales: https://regional.frappe.io/usa/marketplace-sales/tax-computation
- What is sent to TaxJar: https://regional.frappe.io/usa/marketplace-sales/transaction-sync
