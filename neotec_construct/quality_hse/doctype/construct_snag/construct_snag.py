# Copyright (c) 2026, Neotec and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate


class ConstructSnag(Document):
	def validate(self):
		if self.status in ("Fixed", "Verified") and not self.fixed_on:
			self.fixed_on = nowdate()
		if self.status == "Verified":
			if not self.photo_after:
				frappe.msgprint(_("Tip: attach an 'after' photo as evidence of the fix."), indicator="blue")
			self.verified_on = self.verified_on or nowdate()
		if self.status == "Open":
			self.fixed_on = self.verified_on = None
