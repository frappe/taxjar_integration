---
title: "Build an Integration"
description: "The contract for an app that imports sales into ERPNext: set Tax Handling on the first document, book tax on a Tax account, and the TaxJar app keeps the tax."
type: "reference"
---

# Build an Integration

This page is for developers of apps that import sales into ERPNext, for example from Shopify, Amazon or a POS. It describes what the app must do so that the TaxJar app keeps the imported tax correct.

## The Contract

1. **Set two fields on the first document of the sale, before `insert`.** The first document is usually the Sales Order. For an app that makes the invoice directly, it is the Sales Invoice.
2. **Book sales tax on an account of type Tax.** Book shipping on the company's shipping account in TaxJar Setup, so that TaxJar reports it as shipping. Book a charge to the customer (gift wrap, handling) as a positive row on a typed account. Put a customer discount on the item rate or in **Additional Discount**. A negative row (a marketplace fee to the seller) is not sent to TaxJar.
3. **Save with `ignore_permissions`, or as a user with the System Manager role.** Otherwise the server does not accept a new value on a saved document.
4. **Import no TaxJar code and patch no TaxJar function.**

```python
def set_tax_handling(doc, value, platform):
	# A site without the TaxJar app has no such field.
	if doc.meta.has_field("taxjar_tax_handling"):
		doc.taxjar_tax_handling = value
		doc.taxjar_tax_handling_platform = platform


so = frappe.get_doc({"doctype": "Sales Order", ...})
set_tax_handling(so, "Calculated Elsewhere, Filed by ERPNext", "Shopify")
so.insert(ignore_permissions=True)
```

## Fields

| Field | Type | Values |
|---|---|---|
| `taxjar_tax_handling` | Select | `""`, `Calculated Elsewhere, Filed by ERPNext`, `Calculated and Filed Elsewhere` |
| `taxjar_tax_handling_platform` | Data | The platform name, for example `Shopify`, `Amazon`, `eBay`, `Walmart`, `Etsy`, `TikTok Shop`, `Unicommerce` |

The values are a fixed contract. Use the platform names above when they fit, so that the filters and the counts group the same platform together.

## Which Value to Set

| Sale | Value |
|---|---|
| Your own store, where you collect the tax, not connected to TaxJar | `Calculated Elsewhere, Filed by ERPNext` |
| A marketplace collects and remits the tax (Amazon, eBay, Walmart, the Shopify Shop app) | `Calculated and Filed Elsewhere` |
| The channel is connected to TaxJar directly | `Calculated and Filed Elsewhere` |
| Some lines are the marketplace's, some are yours | Split the order: one Sales Order for each. If you cannot split it, use `Calculated Elsewhere, Filed by ERPNext` with only your tax rows. |

The platforms give this fact for each order: Shopify `TaxLine.channelLiable`, Amazon `OrderItem.TaxCollection.Model`, eBay `lineItems[].ebayCollectAndRemitTaxes`. Walmart has no such field: decide by the ship-to state.

## What the TaxJar App Guarantees

- The tax rows stay as the integration wrote them, on every document of the sale.
- The value follows the sale: Sales Order to Delivery Note to Sales Invoice, and an invoice to its credit note. The app also follows `sales_order`, `against_sales_order` and `return_against` when the documents are not made by the ERPNext mappers.
- No TaxJar check stops the integration's submit. A filing that needs data is held with a message, and the submit goes through.
- A partial invoice files only its share of the order's tax.

One case is blocked at submit: an invoice that mixes orders with different values, or an imported order with an item added by hand. Make one invoice for each order.
