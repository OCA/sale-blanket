# Copyright 2026 Camptocamp SA
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # The amounts of a call-off order stay at 0.0, so that its revenue is not
    # counted twice: its blanket order already has it. These totals are only
    # shown on the call-off order, at the prices of its blanket order.
    call_off_tax_totals = fields.Binary(
        string="Call-off Tax Totals",
        compute="_compute_call_off_tax_totals",
        exportable=False,
    )

    @api.depends_context("lang")
    @api.depends(
        "order_type",
        "currency_id",
        "company_id",
        "order_line.call_off_price_subtotal",
        "order_line.call_off_price_total",
    )
    def _compute_call_off_tax_totals(self):
        AccountTax = self.env["account.tax"]
        for order in self:
            if order.order_type != "call_off":
                order.call_off_tax_totals = False
                continue
            # Same totals as an order sold at these prices, see _compute_tax_totals()
            base_lines = [
                line._prepare_base_line_for_taxes_computation(
                    price_unit=line.call_off_price_unit,
                    discount=line.call_off_discount,
                    tax_ids=line.call_off_tax_ids,
                )
                for line in order._get_priced_lines()
            ]
            AccountTax._add_tax_details_in_base_lines(base_lines, order.company_id)
            AccountTax._round_base_lines_tax_details(base_lines, order.company_id)
            order.call_off_tax_totals = AccountTax._get_tax_totals_summary(
                base_lines=base_lines,
                currency=order.currency_id or order.company_id.currency_id,
                company=order.company_id,
            )
