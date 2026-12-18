import frappe

# The older names of the app's print format, newest first.
_OLD_NAMES = ("US Sales Tax (Invoice, DN, CN)", "US Sales Tax Invoice")
_NEW = "US Sales Tax (Invoice DN CN)"


def execute():
	"""Rename the app's print format to "US Sales Tax (Invoice DN CN)".

	The format prints an invoice, a debit note and a credit note, and the name
	says so. The name has no commas: the folder name comes from it, and a comma
	in a file path makes the wheel's RECORD file invalid for uv.

	Before the model sync. The sync then finds the renamed record and updates
	it from the new JSON. After the sync, the new JSON would make a second
	record, and the old one would stay with no files.

	The rename also changes a Sales Invoice default print format that names the
	old format - see after_rename() in frappe's print_format.py.
	"""
	for old in _OLD_NAMES:
		if not frappe.db.exists("Print Format", old):
			continue
		if frappe.db.exists("Print Format", _NEW):
			frappe.delete_doc("Print Format", old, ignore_missing=True, force=True)
		else:
			frappe.rename_doc("Print Format", old, _NEW, force=True)
