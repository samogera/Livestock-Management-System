// Copyright (c) 2025, samogera and contributors
// For license information, please see license.txt

frappe.ui.form.on('Treatment', {

    refresh: function(frm) {
        control_visibility(frm);
    },

    entry_type: function(frm) {
        // Clear the field that doesn't apply
        if (frm.doc.entry_type === "Individual") {
            frm.set_value("group_id", null);
        } else if (frm.doc.entry_type === "Group") {
            frm.set_value("animal_id", null);
        }

        control_visibility(frm);
    },

    product: function(frm) {
        if (frm.doc.product) {
            frappe.db.get_value('Item', frm.doc.product, 'valuation_rate').then(r => {
                frm.set_value('valuation_rate', r.message.valuation_rate);
            });
        }
    },

    quantity: function(frm) { calculate_total(frm); },
    valuation_rate: function(frm) { calculate_total(frm); },

    validate: function(frm) {

        // Block saving if both selected
        if (frm.doc.animal_id && frm.doc.group_id) {
            frappe.throw("You cannot select both Animal ID and Group ID. Choose only one based on the entry type.");
        }

        // Block saving if none selected
        if (!frm.doc.animal_id && !frm.doc.group_id) {
            frappe.throw("Please select either an Animal (for Individual entry) or a Group (for Group entry).");
        }

        // Extra: ensure Entry Type is selected
        if (!frm.doc.entry_type) {
            frappe.throw("Please select an Entry Type (Individual or Group).");
        }
    }
});

function calculate_total(frm) {
    let total = (frm.doc.valuation_rate || 0) * (frm.doc.quantity || 0);
    frm.set_value('total_cost', total);
}

function control_visibility(frm) {
    // If no entry type selected → hide both
    if (!frm.doc.entry_type) {
        frm.toggle_display("animal_id", false);
        frm.toggle_display("group_id", false);
        return;
    }

    // Show/hide fields depending on entry type
    frm.toggle_display("animal_id", frm.doc.entry_type === "Individual");
    frm.toggle_display("group_id", frm.doc.entry_type === "Group");
}
