---
title: "Imported Sales & Marketplaces"
description: "How the app keeps the tax of a Shopify, Amazon or other imported sale: Tax Handling, what is filed to TaxJar, partial invoices, refunds, held filings."
type: "explanation"
---

# Imported Sales & Marketplaces

An integration (Shopify, Amazon, Unicommerce or another app) imports a sale with the tax that the platform already charged. **Tax Handling** on the document tells the app who calculated that tax. The app then keeps the tax as it is and never calculates it again.

## Tax Handling

The integration marks the first document of the sale, usually the Sales Order. The **TaxJar** tab then shows a **Tax Handling** card with two halves: **Calculated By** (the platform, and the order it came from) and **Filed By** ("ERPNext via TaxJar", or the platform when it files the tax itself). Hover the info icon for the details. Native sales keep the usual TaxJar cards.

| Filed By, on the TaxJar Tab | TaxJar Calculates | Filed to TaxJar | Use for |
|---|---|---|---|
| (no Tax Handling card) | Yes | Yes, if the company syncs | Sales that you make in ERPNext |
| ERPNext via TaxJar | No | Yes, with the imported tax | A store where you collect the tax and the store is not connected to TaxJar, for example your own Shopify store |
| The platform | No | No | A marketplace that collects and remits the tax (Amazon, eBay, Walmart, the Shopify Shop app), or any channel that is connected to TaxJar directly |

::: warning A channel connected to TaxJar directly
TaxJar already imports its sales. The integration must mark its sales as not filed, or TaxJar receives each sale two times. Refer to [Build an Integration](/reference/build-an-integration).
:::

## What the App Does

- **Tax rows:** the app keeps the integration's rows. It adds no TaxJar row, and it asks TaxJar nothing when you save.
- **The sale's documents:** the Delivery Note, the Sales Invoice and the credit note take **Tax Handling** from the document that they come from. The value of that document always wins.
- **The form:** the message strip says who calculated the tax, for example "Sales tax was calculated by Shopify." The TaxJar tab shows the **Tax Handling** card in place of the status cards. The extra-charges dialog, the address dialogs, the nexus messages and the exemption fields do not show.
- **The print:** the imported tax prints as the tax line, with "Sales tax calculated by Shopify".
- **Items that you change:** changing an imported transaction is not recommended. The imported tax does not change with the items, and the app cannot work it out, because some items may not be taxable. A yellow strip says so. When you save, a dialog asks again: **Reset Changes** drops your changes, and **Continue** saves them with the imported tax.

## What Is Filed

For **Calculated Elsewhere, Filed by ERPNext**, the app files the invoice with the tax that the integration booked:

| Payload Field | Value |
|---|---|
| **Sales tax** | The rows on accounts of type **Tax**, and the rows on the TaxJar tax account |
| **Shipping** | The rows on the shipping account of the company |
| **Line items** | The items, and one line for each charge row (for example gift wrap) |
| **Negative rows** | Not sent. They are marketplace fees to the seller, not discounts to the customer. |
| **Exemption** | `non_exempt` when the sales tax is not zero |
| **Date** | The date of the Sales Order, which is the date of the sale |

- **Partial invoices:** ERPNext copies the whole tax of the order to each partial invoice. The app files only each invoice's share, and the last invoice of the order files the rest.
- **Refunds:** a credit note files the returned share of what its original invoice filed. When the original is not synced yet, the credit note waits as **Queued** and the app sends it after the original. The hover links to the original with **Open Original Invoice**: when the original failed, fix and sync it, and the credit note follows.
- **Calculated and Filed Elsewhere:** the invoice shows **Excluded** from the draft on, and cancel sends nothing to TaxJar.

## Held Filings

The app never stops the integration's submit. When data is missing, it holds the filing: the status is **Failed**, the hover says what to fix, and the app does not retry by itself. Fix the cause, then click **TaxJar** → **Sync to TaxJar**.

| Message | Fix |
|---|---|
| "{account}" has no Account Type, so TaxJar does not know what this charge is. | Set the **Account Type** of the account to **Tax**, or to the type of the charge. |
| This invoice has no address. | Click **Add Address** or **Select Address** in the hover. The app cancels the invoice and opens an amended invoice with the address. Submit the amended invoice to sync it. |
| This credit note names no original invoice. | Set **Return Against** on the credit note. |

## An Imported Sale That Is Not Marked

When an integration does not mark its sales yet, TaxJar calculates the tax again on top of the imported tax. An orange strip on the form says this, with a link to this section. Update the integration, or ask a System Manager to set its **Tax Handling**.

::: info Who can change Tax Handling
Only a System Manager, through the API or Data Import, on a draft. On a submitted document, cancel it, amend it, and set the value on the new draft. When the value changes from empty, the app removes the TaxJar row.
:::
