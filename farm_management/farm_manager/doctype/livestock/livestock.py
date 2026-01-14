# Copyright (c) 2025, samogera and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

class Livestock(Document):
    """
    Handles the creation, valuation, and life-cycle management of individual livestock assets.
    """
    
    def validate(self):
        """
        Recalculates the total costs from child tables and updates the Closing Valuation Rate.
        """
        # 1. Calculate total costs from child tables
        # NOTE: This assumes the cost field in the child tables is correctly named 'cost'
        self.total_treatment_costs = sum([(d.cost or 0) for d in self.get('livestock_treatments') or []])
        self.total_feeding_costs = sum([(d.cost or 0) for d in self.get('livestock_feedings') or []])
        
        # 2. Calculate Closing Valuation Rate (Opening + Accumulated Costs)
        self.closing_valuation_rate = (
            (self.opening_valuation_rate or 0) + 
            (self.total_treatment_costs or 0) + 
            (self.total_feeding_costs or 0)
        )

    def after_insert(self):
        """
        Runs after the document is first saved (inserted into the database).
        Updates the Animal Group count and creates the initial Journal Entry for asset acquisition.
        """
        # 1. Update Animal Group count
        if self.animal_group:
            group = frappe.get_doc('Animal Group', self.animal_group)
            group.current_count = (group.current_count or 0) + 1
            group.save(ignore_permissions=True)
            
        # 2. Create Journal Entry (JE) for initial asset valuation
        settings = frappe.get_single('Livestock Account Settings')
        if not settings.debit_account or not settings.credit_account:
            frappe.throw("Please set up Debit and Credit Accounts in Livestock Account Settings.")
            
        je = frappe.new_doc('Journal Entry')
        je.posting_date = self.date_of_acquire
        
        # CRITICAL FIX: Removed reference_type/voucher_type to avoid Frappe validation errors
        je.remark = f"Initial valuation for Livestock: {self.name} (Acquisition)" 
        
        # Debit: Asset Account (Increase Livestock Asset Value)
        je.append('accounts', {
            'account': settings.debit_account,
            'debit_in_account_currency': self.opening_valuation_rate,
        })
        # Credit: Acquisition/Provision Account
        je.append('accounts', {
            'account': settings.credit_account,
            'credit_in_account_currency': self.opening_valuation_rate,
        })
        
        je.insert(ignore_permissions=True)
        je.submit()

@frappe.whitelist()
def handle_status_change(docname, new_status, buyer=None, sale_amount=None):
    """
    Handles status changes for disposal (Dead/Missing/Slaughtered) or sale (Sold).
    This function manages group counts, audit logs, and necessary accounting entries.
    """
    doc = frappe.get_doc('Livestock', docname)
    old_status = doc.status
    
    # Validation checks
    if new_status not in ['Sold', 'Dead', 'Missing', 'Slaughtered']:
        frappe.throw(f"Status '{new_status}' is not a valid terminal status.")
    
    if new_status == 'Sold' and not sale_amount:
        frappe.throw("Sale Amount is mandatory when the status is 'Sold'.")

    # Update the document status
    doc.status = new_status
    doc.save(ignore_permissions=True)
    
    # 1. Update Animal Group count (decrease by 1)
    if doc.animal_group:
        group = frappe.get_doc('Animal Group', doc.animal_group)
        group.current_count = max(0, (group.current_count or 0) - 1)
        group.save(ignore_permissions=True)
    
    # 2. Create Audit Record
    audit = frappe.new_doc('Livestock Record Audit')
    audit.livestock_id = doc.name
    audit.activity = f"Status changed from {old_status} to {new_status}"
    audit.date_of_action = frappe.utils.now_datetime()
    audit.valuation_rate = doc.closing_valuation_rate
    audit.insert(ignore_permissions=True)
    audit.submit()
    
    # --- Accounting Logic ---
    
    if new_status in ['Dead', 'Missing', 'Slaughtered']:
        # Manual write-off for disposal/loss (Journal Entry required)
        settings = frappe.get_single('Livestock Account Settings')
        if not settings.debit_account or not settings.write_off_account: 
            frappe.throw("Debit Account (Asset) and Write-Off Account are required in Livestock Account Settings.")

        je = frappe.new_doc('Journal Entry')
        je.posting_date = frappe.utils.today()
        je.remark = f"Write-off of asset value for Livestock: {doc.name} due to status: {new_status}"
        
        # Debit: Write-off/Expense Account (Records the loss)
        je.append('accounts', {
            'account': settings.write_off_account, 
            'debit_in_account_currency': doc.closing_valuation_rate,
        })
        # Credit: Asset Account (Reverses the asset value off the balance sheet)
        je.append('accounts', {
            'account': settings.debit_account, 
            'credit_in_account_currency': doc.closing_valuation_rate,
        })
        je.insert(ignore_permissions=True)
        je.submit()

    elif new_status == 'Sold':
        # Create Sales Invoice (SI) (SI handles COGS/Asset removal and Revenue booking)
        si = frappe.new_doc('Sales Invoice')

        # CRITICAL FIX: Robustly setting customer to prevent AttributeError: 'NoneType' object has no attribute 'payment_terms'
        customer_id = buyer or frappe.db.get_value('Customer', {'default_customer': 1}, 'name')
        if not customer_id:
             customer_id = 'Cash Sales'
        
        si.customer = customer_id
        si.set_onload('is_return', 0)
        
        # Validation Check (Important for robustness)
        if not frappe.db.exists("Customer", customer_id):
            frappe.throw(f"Customer '{customer_id}' does not exist or is misconfigured (missing payment terms). Please create a valid Customer document for the sale.")

        # Set Invoice details
        si.append('items', {
            'item_code': 'Livestock Sale Item', # Ensure this Item exists and is configured
            'qty': 1,
            'rate': sale_amount,
            'amount': sale_amount
        })
        
        # Explicitly set mandatory company fields if they are missing
        if not si.company:
            si.company = frappe.db.get_default("company") or frappe.get_all("Company", limit=1, pluck="name")[0]
        if not si.posting_date:
            si.posting_date = frappe.utils.today()
            
        si.insert(ignore_permissions=True)
        si.submit()
        
    return doc