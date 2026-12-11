> When TaxJar calculates the tax, the data that it uses, why a document can have no tax, and what happens when a quotation becomes an order and an invoice.

# Tax Computation

When you save a quotation, a sales order, a delivery note, a sales invoice, a credit note or a debit note, the sales tax is fetched & applied automatically on your transactions inside ERPNext.

## How the Tax Is Calculated

<ol class="steps icons">
<li data-icon="nexus"><details>
<summary><h3 id="check-for-nexus">Check for Nexus</h3><span>Is there nexus in the ship-to state?</span></summary>

TaxJar charges tax only in the states where you have nexus. A sale shipped to any other state has no tax.

<UsNexusMap :nexus="['CA', 'AZ', 'NY']" />

Refer to [Updating Your Nexus](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/setting-up/updating-your-nexus).

</details></li>
<li data-icon="customer"><details>
<summary><h3 id="check-for-customer-exemption">Check for Customer Exemption</h3><span>Is the customer, or this sale, exempt?</span></summary>

<ExemptionCards kind="customer" />

Refer to [Customer Tax Exemption](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/tax-exemptions/customer-tax-exemption) and [Transaction Tax Exemption](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/tax-exemptions/transaction-tax-exemption).

</details></li>
<li data-icon="product"><details>
<summary><h3 id="check-for-product-exemption">Check for Product Exemption</h3><span>Does the state tax each item?</span></summary>

<ExemptionCards kind="product" />

Refer to [Item Tax Exemption](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/tax-exemptions/item-tax-exemption).

</details></li>
<li data-icon="tax"><details>
<summary><h3 id="sales-taxes-calculated">Sales Taxes Calculated</h3><span>TaxJar returns the tax, and the app adds it to the sale.</span></summary>

TaxJar adds up the rates of the state, the county, the city and any special district. The app adds the tax to the sale.

![The TaxJar Tax Breakdown of a Sales Invoice with the rate and the tax for the state, Cook County, the city of Chicago and a special district, and a total of 10.5%](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-tax-breakdown.webp)

</details></li>
</ol>

## Transaction Types

All six sales documents get sales tax when you save them. The table below shows which ones go to TaxJar when you submit them.

| Document | Tax on Save | Sent on Submit | Sent As |
|---|:-:|:-:|---|
| Quotation | ● | | - |
| Sales Order | ● | | - |
| Delivery Note | ● | | - |
| Sales Invoice | ● | ● | TaxJar Order |
| Credit Note | ● | ● | TaxJar Refund |
| Debit Note | ● | ● | TaxJar Order |

## Dependent Fields

Tax calculation is performed based on these field values, so you need to ensure these are accurate.

| Data | Comes from |
|---|---|
| **Ship from** | The company address with **Preferred Billing Address** set. TaxJar Setup sets it. |
| **Ship to** | The **Shipping Address** of the document. If it is empty, the app asks for one when you save. |
| **Items** | The rate, the quantity and the discount of each item row. |
| **Product tax category** | The **Product Tax Category** of each item. Refer to [Item Tax Exemption](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/tax-exemptions/item-tax-exemption). |
| **Shipping** | The rows on the company's shipping ledger account. |
| **Other charges and discounts** | The other rows of the taxes table. Refer to [Additional Charges & Discounts](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/sales-tax/additional-charges-and-discounts). |
| **Exemption** | The exemption of the [customer](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/tax-exemptions/customer-tax-exemption), or of the [document](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/tax-exemptions/transaction-tax-exemption). |
| **Currency** | A document in another currency is converted to USD with the ERPNext exchange rate. TaxJar's answer is converted back. |

## Tax Applicability Rules

The **TaxJar** tab of a saved sale shows the result of the three [checks](#how-the-tax-is-calculated) as the **Tax Applicability Matrix**. TaxJar charges tax only when all three answers are yes.

:::tabs
== Nexus
**Do you have a nexus here?**

- <Badge type="tip" text="Yes" /> You have nexus in the ship-to state.
- <Badge type="danger" text="No" /> No nexus, so no tax.

![The TaxJar tab of a submitted Sales Invoice with Ship From Los Angeles, Ship To Chicago with destination based tax, and the three Yes cards of the Tax Applicability Matrix](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-tax-matrix.webp)
== Customer
**Is the customer taxable?**

- <Badge type="tip" text="Yes" /> The customer pays tax.
- <Badge type="danger" text="No" /> The customer is exempt.
- <Badge type="warning" text="Yes, but transaction is marked as exempt" /> This sale is exempt.

![The TaxJar tab of a submitted Sales Invoice with Ship From Los Angeles, Ship To Chicago with destination based tax, and the three Yes cards of the Tax Applicability Matrix](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-tax-matrix.webp)
== Product
**Is the product taxable?**

- <Badge type="tip" text="Yes" /> All items are taxable.
- <Badge type="danger" text="No" /> No item is taxable.
- <Badge type="warning" text="Partially" /> Some items are taxable.

![The TaxJar tab of a submitted Sales Invoice with Ship From Los Angeles, Ship To Chicago with destination based tax, and the three Yes cards of the Tax Applicability Matrix](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-tax-matrix.webp)
== Ship From & Ship To
The address that sets the rate has the label **(Origin based tax)** or **(Destination based tax)**. The state decides which one:

| State type | Rate of |
|---|---|
| **Origin-based** | The ship-from address |
| **Destination-based** | The ship-to address |

![The TaxJar tab of a submitted Sales Invoice with Ship From Los Angeles, Ship To Chicago with destination based tax, and the three Yes cards of the Tax Applicability Matrix](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-tax-matrix.webp)
:::

## Tax on Transactions

::: tip
Save the document first. The tax and the breakdown show only after a save.
:::

::::tabs
== Sales Tax Row
![A submitted Sales Invoice with the status Unpaid, and the shipping row and the sales tax row in the Sales Taxes and Charges table](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-sales-tax.webp)

The app puts the tax in the **Sales Tax** row of **Sales Taxes and Charges**, on the TaxJar tax account.
== Tax Breakdown
![The TaxJar Tax Breakdown of a Sales Invoice with the rate and the tax for the state, Cook County, the city of Chicago and a special district, and a total of 10.5%](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-tax-breakdown.webp)

On the **Details** tab, below the totals, open **TaxJar Tax Breakdown**. The table shows the rate and the tax for the state, the county, the city and each special district. **Are shipping charges taxable?** shows whether the state taxes shipping.
== No Tax
![The TaxJar Tax Breakdown section of an exempt invoice with the reason that no tax is charged](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/document-no-tax-reason.webp)

When TaxJar charges no tax, **TaxJar Tax Breakdown** shows the reason in place of the table.

| Reason on the form | Cause |
|---|---|
| Wholesale customer is exempted from taxes, hence no taxes are charged. | The customer has a Wholesale exemption for the ship-to state. Government and Other show the same type of sentence. |
| Wholesale transaction is exempted from taxes, hence no taxes are charged. | The document is marked as exempt with the reason Wholesale. |
| None of the items are taxable in {ship-to}, hence no taxes are charged. | The state does not tax any item on the document. |
| No sales tax applies in {ship-to}, hence no taxes are charged. | TaxJar returned no tax for another reason. |

For other causes, refer to [Missing Sales Tax](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/troubleshoot/missing-sales-tax).
::::

## Tax on Marketplace Sales

A sale imported from Shopify, Amazon or another app keeps the tax of that app. Refer to [Marketplace Tax Computation](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/marketplace-sales/tax-computation).

## Tax Reuse

The app keeps the tax, and does not ask TaxJar again, in these two cases.

:::tabs
== Same Sale Saved Again
The app keeps the sales tax, and does not ask TaxJar again, when all of these are true:

- The data that TaxJar uses did not change. Refer to [Dependent Fields](#dependent-fields).
- The app calculated the tax in the current calendar month.
- Nobody saved TaxJar Setup after the calculation.
- The **Sales Tax** row still has the amount that TaxJar calculated.

This applies when you save a document again, and when you make a sales order from a quotation or an invoice from an order. The new document keeps the tax of the source document, so one sale needs only one request to TaxJar.

The app asks TaxJar again when one of these is not true. For example, if you change the tax amount, or add a second row on the sales tax account, the app asks TaxJar again.
== Part of a Sales Order
When a delivery note or a sales invoice delivers or bills only a part of a sales order, the app calculates the tax of that part from the sales order, and does not ask TaxJar. It uses the rate of each jurisdiction that TaxJar gave for each line of the order, and rounds the tax as TaxJar does. The **TaxJar** tab then says "Tax reused & calculated from Sales Order: SAL-ORD-…" above the Tax Applicability Matrix, with a link to the order.

An invoice made from a delivery note with the same lines keeps the tax of the delivery note. So the sales order, the delivery note and the invoice always show the same tax for the same goods.

The app calculates the tax from the order only when all of these are true. Otherwise it asks TaxJar:

- Each line comes from a line of a submitted sales order, with the same item, product tax category, rate and discount for each unit.
- The order would send TaxJar the same data today: the same addresses, customer, exemption and lines.
- TaxJar calculated the tax of the order in the current calendar month, and its **Sales Tax** row still has that amount.
- The document is in USD, and it is not a return or a debit note.
- Neither document has other charges or discounts in its taxes table.
- If the document has shipping, the lines come from one order, and TaxJar taxes the shipping of that order at the full rate on every line. Some states tax shipping in proportion to the taxable goods, so an order with taxable and exempt lines asks TaxJar.
:::

::: info Why a new month gets a new calculation
TaxJar always uses the rates of the day of the request, and most states and cities change rates on the first day of a month. In a new month, the app asks TaxJar again to get the current rates.
:::
