# Copyright (c) 2025, samogera and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

class Treatment(Document):
    def on_submit(self):
        # 1. Determine which animals are affected (only active animals)
        if self.entry_type == 'Individual':
            animals = [self.animal_id]
        else: # Group entry
            animals = frappe.get_all(
                'Livestock', 
                filters={'animal_group': self.group_id, 'status': 'Active'}, 
                pluck='name'
            )
        
        # 2. Update each Livestock record
        for animal in animals:
            liv = frappe.get_doc('Livestock', animal)
            
            # CRITICAL: Use 'cost' to match Livestock.validate()
            liv.append('livestock_treatments', {
                'treatment_id': self.name,
                'product': self.product,
                'quantity': self.quantity,
                'cost': self.total_cost,  
                'date': self.treatment_date
            })
            liv.save(ignore_permissions=True)
            
            # 3. Create Audit Record
            audit = frappe.new_doc('Livestock Record Audit')
            audit.livestock_id = animal
            audit.activity = f"Treatment applied: {self.name} ({self.product})"
            audit.date_of_action = frappe.utils.now_datetime()
            audit.valuation_rate = liv.closing_valuation_rate 
            audit.insert(ignore_permissions=True)
            audit.submit()
            
        # 4. Create Journal Entry
        settings = frappe.get_single('Livestock Account Settings')
        if not settings.treatments_debit_account:
            frappe.throw("Please set up 'Treatments Debit Account' in Livestock Account Settings.")
            
        je = frappe.new_doc('Journal Entry')
        je.posting_date = self.treatment_date
        
        # FIX: Removed invalid je.voucher_type and reference fields to solve validation error.
        je.remark = f"Treatment cost for {len(animals)} animal(s): {self.name}"
        
        # Debit: Asset/Expense Account
        je.append('accounts', {
            'account': settings.treatments_debit_account,
            'debit_in_account_currency': self.total_cost,
        })
        # Credit: Payment Account
        je.append('accounts', {
            'account': self.treatment_account,
            'credit_in_account_currency': self.total_cost,
        })
        
        je.insert(ignore_permissions=True)
        je.submit()
        
        # Store the JE name for cancellation (requires 'journal_entry' field on Treatment DocType)
        self.db_set('journal_entry', je.name)


    def on_cancel(self):
        # 1. Find all Livestock documents that reference this treatment
        animals = frappe.db.sql("""
            SELECT parent 
            FROM `tabLivestock Treatment` 
            WHERE treatment_id = %s
        """, self.name, as_list=True)
        animals = [a[0] for a in animals]

        # 2. Remove child rows and recalculate costs
        for animal in animals:
            try:
                liv = frappe.get_doc('Livestock', animal)
                liv.livestock_treatments = [
                    d for d in liv.livestock_treatments 
                    if d.treatment_id != self.name
                ]
                liv.save(ignore_permissions=True)
            except Exception as e:
                frappe.log_error(f"Failed to remove treatment {self.name} from Livestock {animal}: {e}")

        # 3. Cancel related Journal Entry
        if self.journal_entry:
            try:
                je_doc = frappe.get_doc('Journal Entry', self.journal_entry)
                if je_doc.docstatus == 1:
                    je_doc.cancel()
            except Exception as e:
                frappe.log_error(f"Failed to cancel Journal Entry {self.journal_entry}: {e}")

        # 4. Delete related Audit Records
        frappe.db.sql("""
            DELETE FROM `tabLivestock Record Audit`
            WHERE activity LIKE %s
        """, (f'%Treatment applied: {self.name}%',))