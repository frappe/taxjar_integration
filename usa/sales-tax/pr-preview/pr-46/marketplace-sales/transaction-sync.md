> What the app sends to TaxJar for a Shopify, Amazon or other imported sale, why a sync of an imported sale fails, and how its credit notes sync to TaxJar.

# Transaction Sync

A sale imported from another app is sent to TaxJar with the tax of that app. Refer to [Tax Handling](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/marketplace-sales/tax-computation#tax-handling).

## What Is Sent to TaxJar

A sale with tax from another app is sent to TaxJar only when its **Tax Handling** is **Calculated Elsewhere, Filed by ERPNext**. The app sends the tax that the integration booked:

| Sent to TaxJar | Value |
|---|---|
| **Sales tax** | The rows on accounts of type **Tax**, and the rows on the TaxJar tax account |
| **Shipping** | The rows on the shipping account of the company |
| **Line items** | The items, and one line for each charge row, for example gift wrap |
| **Negative rows** | Not sent. They are marketplace fees to the seller, not discounts to the customer. |
| **Exemption** | `non_exempt` when the sales tax is not zero |
| **Date** | The date of the Sales Order, which is the date of the sale |

- **Partial invoices:** ERPNext copies the whole tax of the order to each partial invoice. The app sends only each invoice's share, and the last invoice of the order sends the rest.
- **Refunds:** a credit note sends the returned share of what its original invoice sent. Refer to [Credit Note](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/sales-adjustments/credit-and-debit-notes#credit-note).
- **Calculated and Filed Elsewhere:** the invoice shows **Excluded** from the draft on, and a cancel sends nothing to TaxJar.
- **Missing data:** the app never stops the integration's submit. It holds the sync as **Failed**, and the hover shows the fix. Refer to [Failed Syncs](#failed-syncs).

## Failed Syncs

A sale with tax from another app fails when data is missing. The app does not try again by itself. Hover over the status of the invoice to read the message, and click the button below it.

![The TaxJar Status hover of a submitted Sales Invoice: this invoice has no address, please add an address to Lakeview Goods, with the button Add Address](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-46/images/invoice-no-address-hold.webp)

| Message | Fix |
|---|---|
| "{account}" has no Account Type, so TaxJar does not know what this charge is. | Click **Open Account**, set the **Account Type** to **Tax** or to the type of the charge, then sync again. |
| The address "{address}" has no Country, State or ZIP Code that TaxJar can file to. | Click **Open Address**, complete the address, then sync again. |
| This invoice has no address, please add an address to {customer}. | Click **Add Address**. The app cancels the invoice and opens an amended invoice with the address. Submit the amended invoice. |
| This invoice has no address, please select one of the addresses of {customer}. | Click **Select Address**. The app cancels the invoice and opens an amended invoice with the address. Submit the amended invoice. |
| This credit note names no original invoice. | Set **Return Against** on the credit note, then sync again. |

## Credit Notes

A credit note of a sale with tax from another app does not stop when its original invoice is not in TaxJar. It waits as **Queued**, and it syncs on its own after the original. Hover over its status to see the original, and click **Open Original Invoice**. If the original failed, fix it and sync it.
