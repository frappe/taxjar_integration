import frappe


def extend_bootinfo(bootinfo):
	"""Put the guided-setup flag in the desk boot, so the workspace banner shows the
	right state when it draws, with no wait for a server call (issue #50). The flag
	is the same one taxjar_setup.get_setup_status() returns, and it is not a secret."""
	if frappe.session.user == "Guest":
		return
	bootinfo.taxjar_setup_complete = bool(frappe.db.get_single_value("TaxJar Settings", "setup_complete"))
