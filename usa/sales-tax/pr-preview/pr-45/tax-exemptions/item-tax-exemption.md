> Tell TaxJar how states tax each item with a product tax category, for example food, clothing or software. Set it on the item before you sell.

# Item Tax Exemption

A product tax category tells TaxJar how each state taxes an item. For example, some states do not tax clothing or food. An item with no category is taxed as general goods.

::: tip
To set the category on items, you need the **Item Manager** role. Refer to [Roles & Permissions](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/setting-up/roles-and-permissions).
:::

## Find a Category

Find the category in the [TaxJar product tax codes](https://developers.taxjar.com/api/reference/#categories), or in the app:

1. In the TaxJar sidebar, click **Nexus & Product Category**.
2. In **Product Tax Category**, click **{n} categories configured**.

![The Manage nexus & product category page with the nexus states of one company, Arizona and New York, and 870 product tax categories, each with its sync time and a refresh button](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/images/nexus-page.webp)

## Set the Category on an Item

1. Open the **Item**.
2. In **Product Tax Category**, below **Item Group**, select the category.
3. Save the item.

![The Item form with the Product Tax Category list open below Item Group, filtered to clothing categories](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/images/item-form-product-tax-category.webp)

::: warning Set the category before you sell
A document keeps the category that the item had when you added it. A later change on the item does not change that document.
:::

## On a Sale

TaxJar taxes each item by its category and the ship-to state. On the **TaxJar** tab, **Is the product taxable?** shows **Yes**, **No** or **Partially**. Refer to [Tax Applicability Rules](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/sales-tax/tax-computation#tax-applicability-rules).

::::tabs
== Not Taxable

An invoice with only cotton T-shirts (category **Clothing**) ships to New York, where clothing under $110 is exempt. **Is the product taxable?** shows **No**, and the invoice has no tax.

![The TaxJar tab of a Sales Invoice shipped to New York, NY: the Tax Applicability Matrix shows Yes for nexus, Yes for the customer and No for the product](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/images/invoice-product-not-taxable.webp)

== Partially Taxable

The same invoice with an office chair added ships to New York. Only the chair is taxable, so **Is the product taxable?** shows **Partially**, and the tax is on the chair only.

![The TaxJar tab of a Sales Invoice shipped to New York, NY: the Tax Applicability Matrix shows Yes for nexus, Yes for the customer and Partially for the product](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/images/invoice-product-partially-taxable.webp)

::::

The category does not change the tax of a sale imported from another app, because the platform calculated its tax. Refer to [Marketplace Tax Computation](https://regional.frappe.io/usa/sales-tax/pr-preview/pr-45/marketplace-sales/tax-computation).

## Update the Categories

The app gets new categories from TaxJar each week. To get them now:

1. Open **Nexus & Product Category**.
2. In **Product Tax Category**, click the refresh icon.
3. Wait for the message "Product tax categories fetched and updated."

::: info
Only a TaxJar Manager sees the refresh icon. The app adds new categories, and does not change your own.
:::
