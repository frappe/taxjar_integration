> Print quotations, sales orders, delivery notes, invoices, credit notes and debit notes in the US Sales Tax formats, with the tax for each jurisdiction, or build your own format.

# Print Format

The app adds four print formats with the TaxJar tax details:

| Document | Print format |
|---|---|
| Quotation | **US Sales Tax Quotation** |
| Sales Order | **US Sales Tax Sales Order** |
| Delivery Note | **US Sales Tax Delivery Note** |
| Sales Invoice, credit note and debit note | **US Sales Tax (Invoice, DN, CN)** |

Each format becomes the default print format of its document, and **US Company Letter Head** the default letter head, when none is set.

## Print a Document

1. Open the quotation, sales order, delivery note, sales invoice, credit note or debit note.
2. Click the print icon.
3. In **Print Format**, select the US Sales Tax format of the document.
4. Click **Print** or **PDF**.

## What the Format Shows

:::tabs
== Quotation
![A Quotation printed in the US Sales Tax Quotation format with the Valid Till date, the Tax Analysis table, the totals and the Terms and Conditions as a list](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-quotation.webp)
== Sales Order
![A Sales Order printed in the US Sales Tax Sales Order format with the Delivery Date, the Tax Analysis table, the totals and the Terms and Conditions as a list](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-sales-order.webp)
== Delivery Note
![A Delivery Note printed in the US Sales Tax Delivery Note format with the Sales Order Ref., the transport details, the Warehouse column, the Tax Analysis table, the totals and the Received By lines](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-delivery-note.webp)
== Return Receipt
![A returned Delivery Note printed as a Return Receipt in the US Sales Tax Delivery Note format with Return Against, the negative quantity, the negative tax for each jurisdiction and the Received By lines](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-return-receipt.webp)
== Sales Invoice
![A Sales Invoice printed in the US Sales Tax (Invoice, DN, CN) format with the Tax Analysis table, the totals, In Words and the Terms and Conditions as a list](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-invoice-bullets.webp)
== Credit Note
![A Credit Note printed in the US Sales Tax (Invoice, DN, CN) format with the Sales Invoice Ref., the negative amounts, the negative tax for each jurisdiction and the Terms and Conditions as a list](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-credit-note-terms.webp)
== Debit Note
![A Debit Note printed in the US Sales Tax (Invoice, DN, CN) format with the Sales Invoice Ref., the extra amount, its tax for each jurisdiction and the Terms and Conditions as a list](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/print-us-sales-tax-debit-note-terms.webp)
:::

| Part | Shows |
|---|---|
| **Title** | The document type, for example **Quotation**, **Delivery Note** or **Credit Note**, with its number. A returned delivery note shows **Return Receipt**, the US term for goods received back. For an export, **EXPORT** shows below the title. |
| **Dates** | **Date**, and **Valid Till** on a quotation, **Delivery Date** on a sales order, or **Due Date** on an invoice. |
| **References** | **Sales Invoice Ref.**, the original invoice of a credit note or a debit note. **Purchase Order No.**, when the document has one. On a delivery note: **Sales Order Ref.**, **Return Against** on a return, and **Transporter**, **LR No.**, **LR Date** and **Vehicle No.** when they are filled. |
| **Addresses** | **Ship From**, **Bill To** and **Ship To**, with the company Tax ID and the customer Tax ID. |
| **Items** | The item description below the item name, when it is different from the name. On a delivery note, **Batch / Serial No.** and **Warehouse** columns, when a line has them. |
| **Tax Analysis** | The tax for each jurisdiction, and the tax status line, for example "Destination-based tax for {ship-to}". With no tax, it shows "Taxes are not applicable". |
| **Imported Tax** | On a sale with tax from another app, the imported tax is the tax line, with "Sales tax calculated by {platform}", or "Sales tax calculated and collected by {platform}" when the platform files the tax. |
| **Totals** | A **Discount** row above **Grand Total**, for a cash or non-trade discount. A trade discount shows in the item **Discount** column. **In Words** shows below **Grand Total**. |
| **Terms and Conditions** | Below the totals, when the document has terms. |
| **Received By** | On a delivery note, lines for **Received By**, **Signature** and **Date**, for the customer to sign. |

## Build Your Own Format

To change the layout, make your own format from a copy of the app's format:

1. Open the **Print Format** list, and open the US Sales Tax format of the document.
2. In the menu, click **Duplicate**, and give the copy a new name.
3. Change the HTML of the copy.
4. To print with the copy by default, set it as **Default Print Format** of the document in **Customize Form**.

Quotations, sales orders and sales invoices have the same TaxJar fields. The copy can use these fields of the document:

| Field | Holds |
|---|---|
| `doc.taxjar_breakdown_html` | The jurisdiction table. The app fills it in when you print. |
| `doc.taxjar_tax_source` | `origin` or `destination`: the address that sets the rate. |
| `doc.taxjar_ship_to` | The ship-to address that TaxJar used. |
| `doc.taxjar_has_nexus` | `1` when the company has nexus in the ship-to state. |
| `doc.taxjar_customer_taxable` | `0` when the customer is exempt. |
| `doc.taxjar_transaction_exempt` | `1` when the sale is marked as exempt. |
| `doc.taxjar_freight_taxable` | `1` when the state taxes the shipping. |

::: info App updates
App updates change only the app's own format. Your copy keeps your changes, but it does not get the updates of the app's format.
:::
