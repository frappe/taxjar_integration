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

This section is for an app that imports sales into ERPNext from a marketplace, for example Shopify, Amazon, eBay, Walmart, Etsy, TikTok Shop or Unicommerce. The site also has the TaxJar app (`taxjar_integration`) installed. Follow this section so that the TaxJar app keeps the marketplace's tax and files it correctly.

In every case in this section, the marketplace calculated the tax, and the site uses TaxJar for its sales tax. The only question is who files the sale.

The user docs have the same rules for people: https://regional.frappe.io/usa/sales-tax/marketplace-sales/build-an-integration

### Rules

1. Set `taxjar_tax_handling` and `taxjar_tax_handling_platform` on the first document of the sale, before `insert()`.
2. Book the sales tax on an account of type **Tax**.
3. Give each sale a shipping address with a country, a state and a ZIP code.
4. Save with `ignore_permissions=True`.
5. Make one Sales Invoice for each imported order.
6. Set `is_return=1` and `return_against` on a refund.
7. Do not import any module of `taxjar_integration`. Do not patch any of its functions. Read only the two fields in this file.
8. Do not add a tax row on the TaxJar tax account. That row belongs to the TaxJar app.

### The Two Fields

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

### Which Value to Set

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

### Which Document Gets the Value

Set the value on the first document that your app makes. That is usually the Sales Order. If your app makes the Sales Invoice directly, set it on the invoice. A Quotation also takes the value.

The other documents take the value from the document that they come from. The parent value always wins over a value on the child. The TaxJar app follows these links:

| Document | Link that the app reads |
|---|---|
| Sales Order | `items[].prevdoc_docname` (the Quotation) |
| Delivery Note | `items[].against_sales_order` |
| Sales Invoice | `items[].sales_order`, else `items[].delivery_note` |
| Credit note (Sales Invoice with `is_return=1`) | `return_against` |

The ERPNext mappers (`make_delivery_note`, `make_sales_invoice`, `make_sales_return`) set these links. If your app builds the documents itself, set the links.

### Tax Rows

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

### Address

The TaxJar app files the sale to one address, in this order:

1. `shipping_address_name`
2. `customer_address`
3. The customer's address, when the customer has exactly one

The address needs `country`, `state` and `pincode` that TaxJar can file to. Set `shipping_address_name` on every sale. When the app finds no address, it holds the filing with a message, and a user must cancel and amend the invoice.

### Saving

Save with `ignore_permissions=True`. Only Administrator, a user with the System Manager role, or a save with `ignore_permissions` can change the value on a saved document. For other users, the server keeps the old value without an error, and it writes a log line.

A new document keeps the value that it was created with. Set the value before `insert()`, not after.

### Example

```python
import frappe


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
				"description": "Sales tax collected by Shopify",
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

### What the TaxJar App Does

- It keeps your tax rows as you wrote them, on every document of the sale. It adds no TaxJar row and asks TaxJar nothing.
- It does not stop your submit because filing data is missing. It holds the filing, and a user fixes it from the form. Only the errors in the next section stop a submit.
- `Calculated Elsewhere, Filed by ERPNext`: on submit, the invoice's `taxjar_sync_status` goes from `Queued` to `Synced`, or to `Failed` with a message. The sale date sent to TaxJar is the Sales Order's `transaction_date`. A cancel deletes the sale in TaxJar.
- `Calculated and Filed Elsewhere`: the invoice is `Excluded`. Nothing is sent to TaxJar, also on cancel.
- A credit note files the returned share of what its original invoice filed. When the original is not in TaxJar yet, the credit note waits as `Queued` and syncs after the original.

### Errors That Stop a Submit

| Title | Cause | Fix in your app |
|---|---|---|
| Unknown Tax Handling | The value is not one of the three strings. | Write the exact string. |
| Orders Need Separate Documents | One invoice bills orders with different values. | Make one invoice for each order. |
| Items Need Separate Documents | An invoice of an imported order has an item that is not on the order. | Bill the extra item on its own invoice. |

### Messages That Hold a Filing

The submit goes through. The invoice shows `Failed`, and the message tells the user the fix.

| Message starts with | Cause | Prevent it in your app |
|---|---|---|
| "{account}" has no Account Type | A positive row on an account with no Account Type. | Use typed accounts. |
| The address "{address}" has no Country, State or ZIP Code | An incomplete address. | Write all three. |
| This invoice has no address | No address on the invoice, and the customer has none or more than one. | Set `shipping_address_name`. |
| This credit note names no original invoice | A refund without `return_against`, and no single invoice of the same order. | Set `return_against`. |

### Check Your Work

On a test site with the TaxJar app and a TaxJar sandbox key:

1. Import one order of each value. Open each Sales Order. The **TaxJar** tab shows the **Tax Handling** card with **Calculated By** and **Filed By**.
2. Check that the tax rows on the order, the Delivery Note and the invoice are the rows that you wrote.
3. Submit the invoice. For `Calculated Elsewhere, Filed by ERPNext`, wait for **Synced** in the **TaxJar Status** of the invoice. Open **TaxJar API Log** and read the request: `sales_tax`, `shipping` and the line items must match the order.
4. For `Calculated and Filed Elsewhere`, check that the status is **Excluded** and that the API Log has no request for the invoice.
5. Make a partial invoice and a credit note, and check that each files only its share.

An order without the value shows an orange strip on the form: "This transaction looks imported from an external integration that did not set its Tax Handling". When you see it, your app did not set the value.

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
