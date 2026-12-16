# Copyright 2026 Camptocamp SA
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    # A call-off order line keeps a 0.0 price, since it is invoiced on its
    # blanket order. These fields only show the price of the blanket order
    # line, e.g. on the call-off order sent to the customer. Like price_unit
    # and discount, they keep all their decimals: the totals of the call-off
    # order are computed from them, and must match the line amounts.
    call_off_price_unit = fields.Float(
        string="Call-off Unit Price",
        compute="_compute_call_off_price",
        min_display_digits="Product Price",
        help="Unit price of the blanket order line, in the unit of the call-off "
        "order line. For information only: the call-off order line is invoiced "
        "on its blanket order.",
    )
    call_off_discount = fields.Float(
        string="Call-off Discount (%)",
        compute="_compute_call_off_price",
        min_display_digits="Discount",
    )
    call_off_tax_ids = fields.Many2many(
        comodel_name="account.tax",
        string="Call-off Taxes",
        compute="_compute_call_off_price",
    )
    call_off_price_subtotal = fields.Monetary(
        string="Call-off Subtotal",
        compute="_compute_call_off_price",
    )
    call_off_price_total = fields.Monetary(
        string="Call-off Total",
        compute="_compute_call_off_price",
    )

    @api.depends(
        "order_type",
        "display_type",
        "product_id",
        "product_uom_id",
        "product_uom_qty",
        "order_id.blanket_order_id",
        "blanket_line_id.price_unit",
        "blanket_line_id.discount",
        "blanket_line_id.tax_ids",
    )
    def _compute_call_off_price(self):
        call_off_lines = self.filtered(
            lambda line: line.order_type == "call_off" and not line.display_type
        )
        (self - call_off_lines).update(
            {
                "call_off_price_unit": 0.0,
                "call_off_discount": 0.0,
                "call_off_tax_ids": False,
                "call_off_price_subtotal": 0.0,
                "call_off_price_total": 0.0,
            }
        )
        AccountTax = self.env["account.tax"]
        price_lines = call_off_lines._get_call_off_price_lines()
        for line in call_off_lines:
            values = line._get_call_off_price_values(price_lines[line])
            # Same amounts as a line sold at these values, see _compute_amount()
            company = line.company_id or self.env.company
            base_line = line._prepare_base_line_for_taxes_computation(**values)
            AccountTax._add_tax_details_in_base_line(base_line, company)
            AccountTax._round_base_lines_tax_details([base_line], company)
            line.call_off_price_unit = values["price_unit"]
            line.call_off_discount = values["discount"]
            line.call_off_tax_ids = values["tax_ids"]
            line.call_off_price_subtotal = base_line["tax_details"][
                "total_excluded_currency"
            ]
            line.call_off_price_total = base_line["tax_details"][
                "total_included_currency"
            ]

    def _get_call_off_price_lines(self):
        """Return the blanket order line giving its price to each call-off line.

        A confirmed call-off order line is linked to its blanket order line. A
        draft one is not linked yet: it takes the blanket order line it would be
        linked to at confirmation, e.g. the first line of its product on the
        blanket order with a remaining quantity.

        :return: dict ``{call-off order line: blanket order line}``, the blanket
            order line being empty when none matches
        """
        price_lines = {}
        for order, lines in self.grouped("order_id").items():
            unlinked_lines = lines.filtered(lambda line: not line.blanket_line_id)
            for line in lines - unlinked_lines:
                price_lines[line] = line.blanket_line_id
            if not unlinked_lines:
                continue
            matching = self._match_lines_to_blanket(
                unlinked_lines, order.blanket_order_id.order_line
            )
            for call_off_lines, blanket_lines in matching.values():
                for line in call_off_lines:
                    price_lines[line] = blanket_lines[:1]
        # A cancelled line is left out of the matching
        for line in self:
            price_lines.setdefault(line, self.browse())
        return price_lines

    def _get_call_off_price_values(self, blanket_line):
        """Return the price of the call-off order line from its blanket order line.

        The blanket order price is converted into the unit of the call-off order
        line: a blanket order line at 120.0 per dozen gives 10.0 per unit.

        :param blanket_line: blanket order line, may be empty
        :return: dict with the ``price_unit``, ``discount`` and ``tax_ids`` keys,
            as expected by ``_prepare_base_line_for_taxes_computation()``
        """
        self.ensure_one()
        if not blanket_line:
            return {
                "price_unit": 0.0,
                "discount": 0.0,
                "tax_ids": self.env["account.tax"],
            }
        return {
            "price_unit": blanket_line.product_uom_id._compute_price(
                blanket_line.price_unit, self.product_uom_id
            ),
            "discount": blanket_line.discount,
            "tax_ids": blanket_line.tax_ids,
        }
