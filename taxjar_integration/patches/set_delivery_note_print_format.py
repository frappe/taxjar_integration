from taxjar_integration.install import set_default_print_format


def execute():
	"""Make the app's Delivery Note format the default on an upgraded site.

	Only this doctype, and only when it has no default yet. The earlier patches
	already ran for the other doctypes, and a site that cleared one of those
	defaults keeps it clear.
	"""
	set_default_print_format(("Delivery Note",))
