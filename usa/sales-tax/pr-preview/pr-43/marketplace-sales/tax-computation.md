> How the app keeps the tax of a Shopify, Amazon or other imported sale: Tax Handling, edits, items from two systems, and the sales with no Tax Handling.

# Tax Computation

An integration, such as Shopify, Amazon or Unicommerce, imports a sale with the tax that the platform already charged. **Tax Handling** on the sale tells the app who calculated that tax, so the app keeps the tax and does not ask TaxJar.

## Tax Handling

An imported sale has one of two cases. In both cases, the marketplace calculates the tax, and you use TaxJar for your sales tax.

:::tabs
== Filed by ERPNext

The marketplace calculates the tax, but it does not file the sale. ERPNext sends the sale to TaxJar, so that TaxJar files it. The **Tax Handling** card on the **TaxJar** tab shows **Filed By** ERPNext via TaxJar.

![The TaxJar tab of an imported Sales Order with the Tax Handling card: Calculated By Shopify, Filed By ERPNext via TaxJar](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/order-tax-handling-card.webp)

== Filed by the Marketplace

The marketplace calculates the tax and files the sale. ERPNext does not send the sale to TaxJar. The **Tax Handling** card on the **TaxJar** tab shows the marketplace for **Calculated By** and **Filed By**.

![The TaxJar tab of an imported Sales Order with the strip Sales tax was calculated and filed by Amazon, and the Tax Handling card: Calculated By Amazon, Filed By Amazon](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/order-marketplace-filed-card.webp)

:::

::: warning A Channel Connected to TaxJar Directly
TaxJar already imports its sales. The integration must mark its sales as filed by the platform, or TaxJar receives each sale two times. Refer to [Build an Integration](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/marketplace-sales/build-an-integration).
:::

Hover the info icon on the **Tax Handling** card for the details. On a Delivery Note or a Sales Invoice, the card also links to the order.

- **Tax rows:** the app keeps the integration's rows. It adds no TaxJar row, and it asks TaxJar nothing when you save.
- **The sale's documents:** the Delivery Note, the Sales Invoice and the credit note take **Tax Handling** from the document that they come from.
- **The form:** the message strip says who calculated the tax, for example "Sales tax was calculated by Shopify." The extra-charges dialog, the address dialogs, the nexus messages and the exemption fields do not show.
- **Filing:** refer to [What Is Sent to TaxJar](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/marketplace-sales/transaction-sync#what-is-sent-to-taxjar).

## Edit an Imported Sale

Changing an imported sale is not recommended. The imported tax does not change with the items, and the app cannot work it out, because some items may not be taxable. A yellow strip says so. When you save, a dialog asks again: **Reset Changes** drops your changes, and **Continue** saves them with the imported tax.

## Items From Two Systems

One invoice can file the tax of one system only. A draft that mixes them, for example an imported order with an item added in ERPNext, shows a yellow strip with **See Details**. The link opens a card on the **TaxJar** tab that lists the items of each system.

![A draft Sales Invoice with the yellow strip about LAPTOP added in ERPNext, and the card on the TaxJar tab with the Shopify item, the added item, and the button Keep Shopify Items](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/invoice-mixed-card.webp)

- **Items added in ERPNext:** click **Keep {platform} Items**. The app removes the added items and saves the draft. Bill them on a separate invoice.
- **Orders from two or more systems:** click **Choose Items to Keep**, select the items of one system, and click **Keep & Save**.

When you submit a mixed draft, the dialog **Choose Items to Keep** opens with the recommended items selected. **Keep & Submit** removes the other items and submits the invoice.

## Unmarked Imported Sales

When an integration does not set **Tax Handling** yet, TaxJar calculates the tax again on top of the imported tax. An orange strip on the form, and an alert in the extra-charges dialog, say so with a link to this section. Update the integration, or ask your ERPNext administrator to set its **Tax Handling**.

![A draft Sales Order with the orange strip that says the transaction looks imported from an integration that did not set its Tax Handling, with the link Refer Docs](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-43/images/order-unmarked-import-strip.webp)

::: info Who Can Change Tax Handling
The field is read-only on the form. Your ERPNext administrator sets it through the API or Data Import, on a draft. On a submitted document, cancel it, amend it, and set the value on the new draft. When the value changes from empty, the app removes the TaxJar row.
:::
