// Copyright (c) 2025, samogera and contributors
// For license information, please see license.txt

frappe.ui.form.on('Livestock', {
    refresh: function(frm) {
        if (frm.doc.status === 'Active') {
            frm.add_custom_button(__('Activity'), function() {
                frappe.prompt([
                    {label: 'Reason for Termination', fieldname: 'reason', fieldtype: 'Select', options: 'Sold\nDead\nMissing\nSlaughtered', reqd: 1},
                    {label: 'Buyer Name', fieldname: 'buyer', fieldtype: 'Data', depends_on: 'eval:doc.reason=="Sold"'},
                    {label: 'Sale Amount', fieldname: 'sale_amount', fieldtype: 'Currency', depends_on: 'eval:doc.reason=="Sold"'}
                ], function(values) {
                    frappe.call({
                        method: 'farm_management.farm_manager.doctype.livestock.livestock.handle_status_change',
                        // FIX: Renamed 'reason' to 'new_status' to match the Python function
                        args: {docname: frm.doc.name, new_status: values.reason, buyer: values.buyer, sale_amount: values.sale_amount}, 
                        callback: function(r) {
                            frm.reload_doc();
                        }
                    });
                }, __('Enter Termination Details'));
            });
        }
    },
    
    animal_type: function(frm) {
        frm.set_query('breed', function() {
            return { filters: { animal_type: frm.doc.animal_type } };
        });
        frm.set_query('animal_group', function() {
            return { filters: { animal_type: frm.doc.animal_type } };
        });
    },
    
    opening_valuation_rate: function(frm) { calculate_closing(frm); },
    total_treatment_costs: function(frm) { calculate_closing(frm); },
    total_feeding_costs: function(frm) { calculate_closing(frm); }
});

function calculate_closing(frm) {
    let closing = (frm.doc.opening_valuation_rate || 0) + (frm.doc.total_treatment_costs || 0) + (frm.doc.total_feeding_costs || 0);
    frm.set_value('closing_valuation_rate', closing);
}