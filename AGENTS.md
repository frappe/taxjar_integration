# AGENTS.md

This file is for coding agents and for the people who direct them. It covers how the TaxJar Integration app works, how to use it, how to build on top of it, and how to change it.

The app adds US sales tax to ERPNext. It gets the sales tax from TaxJar on Quotation, Sales Order, Delivery Note and Sales Invoice. It sends submitted invoices and credit notes to TaxJar, so that TaxJar AutoFile can file the returns.

- User docs: https://regional.frappe.io/usa/sales-tax/
- Source of the user docs: `docs/` (VitePress)
- Rules for an app that imports marketplace sales: [Build an Integration](#build-an-integration), below

## For Users of the App

When a user asks how to do something in the app, answer from the user docs. The source code is the truth for every label, status and message, so check the code when the docs and the code do not agree.

| Task | Where |
|---|---|
| Connect a company to TaxJar, map the ledgers, set the address and the features | **TaxJar Setup** page, `/app/taxjar-setup` |
| See the sync status of each invoice and credit note, and send failed ones again | **TaxJar Transaction Sync** page (`taxjar-transactions`) |
| Set customer exemptions, one customer or many | **TaxJar Customers** page (`taxjar-customers`) |
| See the nexus states and the product tax categories | **TaxJar Nexus** page (`taxjar-nexus`) |
| Read each request to TaxJar and its response | **TaxJar API Log** list |
| See why a sale has its tax | The **TaxJar** tab of the document: the addresses and the **Tax Applicability Matrix** |

Roles: the app has no roles of its own. It uses the ERPNext roles. **Accounts Manager** can set up the app (write access to TaxJar Settings). **Accounts User** can work with invoices and syncs (read access). The docs page `/setting-up/roles-and-permissions` owns the full list of the rights for each task.

Every configuration change goes through TaxJar Setup. A link in the UI to a setting opens `/app/taxjar-setup?focus=<step>`, never the TaxJar Settings form.

## Build on Top of the App

### Public contract

Use only these parts from another app. Everything else is internal and can change.

- **Custom fields that start with `taxjar_`** on Quotation, Sales Order, Delivery Note, Sales Invoice (and their item tables), Item, Customer and Address. Read them. Write only the two Tax Handling fields below.
- **Tax Handling**: `taxjar_tax_handling` and `taxjar_tax_handling_platform`. An app that imports sales sets them on the first document of the sale. The values are a fixed contract: `""`, `Calculated Elsewhere, Filed by ERPNext`, `Calculated and Filed Elsewhere`. Refer to [Build an Integration](#build-an-integration).
- **Jinja methods** for print formats: `get_company_config` and `get_taxjar_print_context` (see `hooks.py`).
- **Whitelisted methods** that the desk calls, for example `get_tax_handling_summary` in `external_tax.py`. They exist for this app's own forms. Do not depend on their response shape.

Do not import a module of `taxjar_integration` from another app, and do not patch its functions. Check `doc.meta.has_field("taxjar_tax_handling")` before you write the fields, because a site without this app does not have them.

### How a sale gets its tax

The `doc_events` in `taxjar_integration/hooks.py` run in this order on Quotation, Sales Order, Delivery Note and Sales Invoice:

1. `before_validate`: `strip_foreign_company_tax_rows`, then `external_tax.apply_tax_handling`. The second one copies Tax Handling from the parent document.
2. `validate`: `set_sales_tax` asks TaxJar for the tax, or keeps the tax when nothing changed since the last calculation. It does not ask TaxJar for a sale with Tax Handling.
3. `before_submit`: `external_tax.validate_tax_handling_consistency` stops an invoice that mixes tax from two systems.

On Sales Invoice only:

4. `on_submit`: `enqueue_taxjar_sync` sends the invoice or the credit note to TaxJar in the background.
5. `on_cancel`: `enqueue_taxjar_delete` deletes it in TaxJar.

`taxjar_sync_status` on the invoice is `Excluded`, `Queued`, `Synced` or `Failed`.

### Scheduled jobs

All of them are in `taxjar_integration/taxjar_integration/tasks.py`, except the telemetry job:

| When | Job |
|---|---|
| Every 15 minutes | Retry failed invoice syncs, failed customer syncs and pending customer removals |
| Daily | Delete old API logs, update the nexus list from TaxJar |
| Daily, long queue | Telemetry snapshot of the feature state |
| Weekly | Update the product tax categories from TaxJar |

## Build an Integration

This section is for apps that import marketplace sales into ERPNext, for example from Shopify, Amazon or Unicommerce, on a site with the TaxJar app. In every case in this section, the marketplace calculated the tax, and the site uses TaxJar for its sales tax.

The section has four parts: the contract that the TaxJar app guarantees, the recommended practices, the decisions that the integration makes, and the limits. The user docs have the same text: https://regional.frappe.io/usa/sales-tax/marketplace-sales/build-an-integration

### Contract

The TaxJar app guarantees these behaviours. They are the same on every site that has the fields.

#### The Two Fields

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

#### Which Document Gets the Value

The value can be set on a Quotation, a Sales Order, a Delivery Note or a Sales Invoice. A document takes the value of the document that it comes from, and that value wins over its own:

| Document | Link That the App Reads |
|---|---|
| **Sales Order** | `items[].prevdoc_docname`, the Quotation |
| **Delivery Note** | `items[].against_sales_order` |
| **Sales Invoice** | `items[].sales_order`, else `items[].delivery_note` |
| **Credit note** | `return_against` |

The ERPNext mappers set these links.

A new document keeps the value that it is created with, for any user. On a saved document, only Administrator, a user with the System Manager role, or a save with `ignore_permissions` can change the value. For another user, the server keeps the old value without an error and writes a log line. When the value changes from empty to a value, the app removes the tax row that it wrote itself.

#### Tax Rows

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

#### Address

For a sale with `Calculated Elsewhere, Filed by ERPNext`, the app files to the first of these addresses:

1. The shipping address (`shipping_address_name`)
2. The billing address (`customer_address`)
3. The customer's address, when the customer has exactly one

The address needs a country, a state and a ZIP code. With no address, the filing is held, and a user must cancel and amend the invoice.

#### Credit Notes

A credit note files the returned share of what its original invoice filed. The app finds the original by `return_against`, else by the one submitted invoice of the same Sales Order. When the original is not in TaxJar yet, the credit note waits as **Queued** and syncs after the original.

#### Errors That Stop a Submit

| Title | Cause |
|---|---|
| **Unknown Tax Handling** | The value is not one of the three values. |
| **Orders Need Separate Documents** | One invoice bills orders with different values. |
| **Items Need Separate Documents** | An invoice of an order with a value has an item that is not on the order. |

Missing filing data never stops a submit. The app holds the filing with a message instead. The messages are in [Failed Syncs](https://regional.frappe.io/usa/sales-tax/marketplace-sales/transaction-sync#failed-syncs).

### Recommended Practices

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

### Decisions for the Integration

The integration decides these. The points below can help.

- **Who files the tax.** A marketplace facilitator files the tax itself. A store files it through ERPNext and TaxJar, unless the store is also connected to TaxJar directly. In that case, TaxJar already has the sales, and `Calculated Elsewhere, Filed by ERPNext` sends each sale two times.
- **Where the value comes from.** Who files can differ for each order, and some platforms give it on the order. A direct connection between the store and TaxJar does not show on the order. An integration can use the order data, a setting, or both.
- **Orders with lines from two sides.** When the marketplace owns some lines and the seller owns the others, the document can hold only one value. The integration can split the order, or choose one value.
- **When to set the value.** Before `insert` needs no permission. A later change needs one.

Fields on the platform orders that may show who files the tax. We did not test them against the platform APIs:

- Shopify: `TaxLine.channelLiable`
- Amazon: `OrderItem.TaxCollection.Model`
- eBay: `lineItems[].ebayCollectAndRemitTaxes`

### Limits

| Limit | Effect |
|---|---|
| **One value for each document** | An order cannot have two values. Split it, or choose one value. |
| **The source document's value wins** | A Delivery Note or an invoice cannot have a value that differs from its source. |
| **One value for each invoice** | One invoice cannot bill orders with different values. |
| **Three values only** | No value means "TaxJar calculates in ERPNext, but ERPNext does not file". |
| **Fixed rules for the tax rows** | A positive row on a typed account that is not Tax is always sent as a line item. |
| **Fixed address order** | Shipping address, then billing address, then the customer's only address. |

### Example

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

### Check Your Work

Use a test site with the TaxJar app in Sandbox mode.

1. Import one order with each value. On the **TaxJar** tab of each order, the **Tax Handling** card shows **Calculated By** and **Filed By**.
2. Check that the tax rows on the order, the Delivery Note and the invoice are the rows that you wrote.
3. Submit an invoice of `Calculated Elsewhere, Filed by ERPNext`, and wait for **Synced**. In the **TaxJar API Log**, check that the sales tax, the shipping and the line items match the order.
4. Submit an invoice of `Calculated and Filed Elsewhere`. Check that it is **Excluded** and that the API Log has no request for it.
5. Make a partial invoice and a credit note. Check that each files only its share.

An order without a value shows an orange strip on the form. Refer to [Unmarked Imported Sales](https://regional.frappe.io/usa/sales-tax/marketplace-sales/tax-computation#unmarked-imported-sales).

## Repository Layout

| Path | What it holds |
|---|---|
| `taxjar_integration/hooks.py` | Doc events, scheduler, desk JS, install and uninstall hooks |
| `taxjar_integration/install.py`, `uninstall.py` | Custom fields, workspace, letter head, and their removal |
| `taxjar_integration/taxjar_integration/taxjar_integration.py` | The core: tax calculation, sync, addresses, customers |
| `taxjar_integration/taxjar_integration/external_tax.py` | Tax Handling: sales whose tax an integration calculated |
| `taxjar_integration/taxjar_integration/derived_tax.py` | Tax on lines made from Sales Order lines, without a TaxJar call |
| `taxjar_integration/taxjar_integration/legacy_check.py` | The check of invoices submitted before the upgrade from version 15 |
| `taxjar_integration/taxjar_integration/tasks.py` | The scheduled jobs |
| `taxjar_integration/taxjar_integration/doctype/` | TaxJar Settings and its child tables, API Log, API Credential, Product Tax Category |
| `taxjar_integration/taxjar_integration/page/` | The desk pages: Setup, Transaction Sync, Customers, Nexus |
| `taxjar_integration/taxjar_integration/print_format/` | The US Sales Tax print formats |
| `taxjar_integration/public/js/` | Desk scripts. `taxjar_utils.js` is shared by all forms. `taxjar_integration.bundle.js` is the bundle entry. |
| `taxjar_integration/telemetry/` | Usage counts and the CSAT survey |
| `taxjar_integration/patches/` | Migration patches |
| `tests/js/` | Vitest tests of the desk scripts |
| `docs/` | The user docs site. `docs/STYLE.md` is its style guide. |
| `scripts/audit_conventions.py` | App convention checks that CI runs |

Python tests are next to the code, in `test_*.py` files.

## Change the App

### Branches

- `develop` is the main branch, for Frappe and ERPNext version 17 (in development). Open pull requests against `develop`.
- `version-16` is for Frappe 16.50.0 and ERPNext 16.52.0 or later. `pyproject.toml` on each branch has the exact range.
- This file is on both branches. Do not add to it a fact that is true on one branch only.
- A change that version 16 also needs gets the label `backport-version-16`. When the pull request merges, a second pull request opens against `version-16` with the same commits.
- The public docs come from `version-16`, so a docs change also needs the label.

### Checks to run before a push

Run all four. CI runs the same checks.

```bash
# 1. Server tests (a site with ERPNext and this app, allow_tests on)
bench --site <site> run-tests --app taxjar_integration

# 2. Client tests (Node.js 24 or later, no site needed)
npm ci && npm test

# 3. Semgrep with the Frappe rules
git clone --depth 1 https://github.com/frappe/semgrep-rules.git /tmp/frappe-semgrep-rules
semgrep --config /tmp/frappe-semgrep-rules/rules \
        --exclude '*/node_modules/*' --exclude '*/dist/*' \
        --metrics off --error taxjar_integration

# 4. App conventions
python scripts/audit_conventions.py
```

Run the Vitest tests for every change to a desk script. The server tests do not load the desk scripts.

### Rules for the code

- Give every `frappe.throw` a `title`. `audit_conventions.py` checks this.
- Use `enqueue_after_commit=True` on `frappe.enqueue`, or add the reason to the list in `audit_conventions.py`.
- Keep each `_()` string in one literal on one line. For a string with quotes inside, use single quotes outside. Semgrep stops a `_()` string that is split across lines.
- Do not write to records that a test reads from the site. Make the test's own records.
- A test that patches a function must patch the name that the code under test calls. `audit_conventions.py` checks that each mock target exists.
- Field labels and button labels use Title Case. An empty table cell shows `-`.
- A commit message for a security fix describes the change, not the weakness.

### Run the desk while you change it

- `bench start` runs `bench watch`, which builds the bundle when a file changes. Do not run `bench build` at the same time. Two builds at once can leave `public/dist/js` empty. To force a rebuild, touch `taxjar_integration/public/js/taxjar_integration.bundle.js`.
- With `developer_mode` off, the site caches the `doctype_js` files. Run `bench --site <site> clear-cache` after you change one.
- The web server keeps `assets.json` in memory for up to 10 minutes. After a rebuild, a page can still ask for the old bundle file name until then.

### TaxJar API behavior

- TaxJar answers a delete with a 2xx status under every provider, also when it deletes nothing. A delete must use the same provider as the create.
- Use a TaxJar sandbox API token for tests. The sandbox calculates tax but does not file.

## Docs

- `cd docs && npm run docs:dev` serves the site at `http://localhost:5180`.
- `python3 docs/scripts/lint.py` checks the frontmatter, the links and the anchors. `npm run docs:build` in `docs/` must pass.
- Follow `docs/STYLE.md`: the terms, Title Case headings, a description of 150 to 160 characters, and one owner page for each fact.
- Files in `docs/src/public/` are served as they are.
- `llms.txt` on the docs site links to this file for coding agents. Keep the rules for agents here, in one place.
- Public text, such as pull requests, issues and docs, names roles and products. It does not name a person's fork, runner, host or key.
