> The contract for an app that imports sales into ERPNext: set Tax Handling on the first document, book tax on a Tax account, and the TaxJar app keeps the tax.

# Build an Integration

This page is for developers of apps that import marketplace sales into ERPNext, for example from Shopify, Amazon or Unicommerce. In every case on this page, the marketplace calculated the tax, and the site uses TaxJar for its sales tax.

The page has four parts: the contract that the TaxJar app guarantees, the recommended practices, the decisions that the integration makes, and the limits.

::: tip For Your Coding Agent
Give your agent the [AGENTS.md of the app](repo:AGENTS.md#build-an-integration). Its Build an Integration section has the same text as this page.
:::

## Contract

The TaxJar app guarantees these behaviours. They are the same on every site that has the fields.

### The Two Fields

| Field | Type | Values |
|---|---|---|
| `taxjar_tax_handling` | Select | `""` (TaxJar calculates the tax, as for a sale made in ERPNext), `Calculated Elsewhere, Filed by ERPNext`, `Calculated and Filed Elsewhere` |
| `taxjar_tax_handling_platform` | Data | Any platform name. Empty shows as "External Integration". |

Any other value of `taxjar_tax_handling` stops the save with "Unknown Tax Handling".

With either value set, the TaxJar app keeps the integration's tax rows as they are, on every document of the sale. It adds no TaxJar row, and it asks TaxJar nothing.

| Value | Sent to TaxJar | Sync Status of the Invoice |
|---|---|---|
| `Calculated Elsewhere, Filed by ERPNext` | The invoice, with the integration's tax. A cancel deletes it in TaxJar. | **Queued**, then **Synced**, or **Failed** with a message |
| `Calculated and Filed Elsewhere` | Nothing, also on cancel | **Excluded** |

### Which Document Gets the Value

The value can be set on a Quotation, a Sales Order, a Delivery Note or a Sales Invoice. A document takes the value of the document that it comes from, and that value wins over its own:

| Document | Link That the App Reads |
|---|---|
| **Sales Order** | `items[].prevdoc_docname`, the Quotation |
| **Delivery Note** | `items[].against_sales_order` |
| **Sales Invoice** | `items[].sales_order`, else `items[].delivery_note` |
| **Credit note** | `return_against` |

The ERPNext mappers set these links.

A new document keeps the value that it is created with, for any user. On a saved document, only Administrator, a user with the System Manager role, or a save with `ignore_permissions` can change the value. For another user, the server keeps the old value without an error and writes a log line. When the value changes from empty to a value, the app removes the tax row that it wrote itself.

### Tax Rows

For a sale with `Calculated Elsewhere, Filed by ERPNext`, the app sorts each row by its account when it files the invoice:

| Row | Sent to TaxJar As |
|---|---|
| **Account of type Tax, or the TaxJar tax account of the company** | The sales tax of the sale |
| **The shipping account of the company in TaxJar Setup** | Shipping |
| **Positive amount, account with another Account Type** | One extra line item, for example gift wrap |
| **Negative amount** | Not sent. The app reads it as a marketplace fee to the seller. |
| **Positive amount, account with no Account Type** | Nothing. The filing is held until a user sets the Account Type. |

The app spreads the sales tax over the line items that it sends to TaxJar, by the amount of each line.

ERPNext copies an "Actual" row in full to every partial invoice of an order. The app files only each invoice's share, and the invoice that bills the rest of the order files what is left. The share of each item comes from the order's `item_wise_tax_details`. When that table has no rows for the tax, for example with `dont_recompute_tax`, the share comes from the net amount of each item.

TaxJar gets the date of the Sales Order as the date of the sale.

### Address

For a sale with `Calculated Elsewhere, Filed by ERPNext`, the app files to the first of these addresses:

1. The shipping address (`shipping_address_name`)
2. The billing address (`customer_address`)
3. The customer's address, when the customer has exactly one

The address needs a country, a state and a ZIP code. With no address, the filing is held, and a user must cancel and amend the invoice.

### Credit Notes

A credit note files the returned share of what its original invoice filed. The app finds the original by `return_against`, else by the one submitted invoice of the same Sales Order. When the original is not in TaxJar yet, the credit note waits as **Queued** and syncs after the original.

### Errors That Stop a Submit

| Title | Cause |
|---|---|
| **Unknown Tax Handling** | The value is not one of the three values. |
| **Orders Need Separate Documents** | One invoice bills orders with different values. |
| **Items Need Separate Documents** | An invoice of an order with a value has an item that is not on the order. |

Missing filing data never stops a submit. The app holds the filing with a message instead. The messages are in [Failed Syncs](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/marketplace-sales/transaction-sync#failed-syncs).

## Recommended Practices

The app does not enforce these. Each one avoids a known problem.

- **Check for the field first** with `doc.meta.has_field("taxjar_tax_handling")`. A site without the TaxJar app, or with an older version, does not have it.
- **Set the value before `insert`.** Then no permission is needed, and every document made from it takes the value.
- **Use a common platform name** when it fits: `Shopify`, `Amazon`, `eBay`, `Walmart`, `Etsy`, `TikTok Shop`, `Unicommerce`. The filters and the counts then group the same platform.
- **Write each charge as an "Actual" row with `dont_recompute_tax` set.** Then ERPNext keeps the amount when it recalculates the document.
- **Book tax, shipping and charges on accounts with an Account Type.** A row on an account with no type holds the filing.
- **Set a shipping address** on a sale that ERPNext files. Without one, a user must cancel and amend the invoice.
- **Use the ERPNext mappers**, or set the links in the table above. Without a link, a document does not take the value of its source.
- **Set `return_against` on a refund.** Without it, the app must find the original by the order, and that fails when the order has more than one invoice.
- **Put a customer discount on the item rate or in Additional Discount.** A negative tax row is read as a fee to the seller.
- **Use only the fields on this page.** The functions and the other modules of the TaxJar app are internal, and they can change in any release.

## Decisions for the Integration

The integration decides these. The points below can help.

- **Who files the tax.** A marketplace facilitator files the tax itself. A store files it through ERPNext and TaxJar, unless the store is also connected to TaxJar directly. In that case, TaxJar already has the sales, and `Calculated Elsewhere, Filed by ERPNext` sends each sale two times.
- **Where the value comes from.** Who files can differ for each order, and some platforms give it on the order. A direct connection between the store and TaxJar does not show on the order. An integration can use the order data, a setting, or both.
- **Orders with lines from two sides.** When the marketplace owns some lines and the seller owns the others, the document can hold only one value. The integration can split the order, or choose one value.
- **When to set the value.** Before `insert` needs no permission. A later change needs one.

Fields on the platform orders that may show who files the tax. We did not test them against the platform APIs:

- Shopify: `TaxLine.channelLiable`
- Amazon: `OrderItem.TaxCollection.Model`
- eBay: `lineItems[].ebayCollectAndRemitTaxes`

## Limits

| Limit | Effect |
|---|---|
| **One value for each document** | An order cannot have two values. Split it, or choose one value. |
| **The source document's value wins** | A Delivery Note or an invoice cannot have a value that differs from its source. |
| **One value for each invoice** | One invoice cannot bill orders with different values. |
| **Three values only** | No value means "TaxJar calculates in ERPNext, but ERPNext does not file". |
| **Fixed rules for the tax rows** | A positive row on a typed account that is not Tax is always sent as a line item. |
| **Fixed address order** | Shipping address, then billing address, then the customer's only address. |

## Example

One possible import of an order. `tax_handling_for(order)` stands for the integration's own decision.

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
		so.taxjar_tax_handling = tax_handling_for(order)
		so.taxjar_tax_handling_platform = "Shopify"
	so.insert()
	so.submit()

	# The mapper sets items[].sales_order, so the invoice takes the value.
	si = make_sales_invoice(so.name)
	si.insert()
	si.submit()
```

## Check Your Work

Use a test site with the TaxJar app in Sandbox mode.

1. Import one order with each value. On the **TaxJar** tab of each order, the **Tax Handling** card shows **Calculated By** and **Filed By**.
2. Check that the tax rows on the order, the Delivery Note and the invoice are the rows that you wrote.
3. Submit an invoice of `Calculated Elsewhere, Filed by ERPNext`, and wait for **Synced**. In the **TaxJar API Log**, check that the sales tax, the shipping and the line items match the order.
4. Submit an invoice of `Calculated and Filed Elsewhere`. Check that it is **Excluded** and that the API Log has no request for it.
5. Make a partial invoice and a credit note. Check that each files only its share.

An order without a value shows an orange strip on the form. Refer to [Unmarked Imported Sales](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/marketplace-sales/tax-computation#unmarked-imported-sales).
