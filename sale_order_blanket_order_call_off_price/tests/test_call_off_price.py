# Copyright 2026 Camptocamp SA
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import freezegun
from lxml import html

from odoo import Command
from odoo.tests import Form, tagged

from odoo.addons.sale_order_blanket_order.tests.common import (
    SaleOrderBlanketOrderCase,
)


@tagged("post_install", "-at_install")
class TestCallOffPrice(SaleOrderBlanketOrderCase):
    """Prices of the blanket order shown on its call-off orders."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # 200.0 per unit, 10% discount, fixed tax of 10.0 per unit
        cls.blanket_line = cls.blanket_so.order_line.filtered(
            lambda line: line.product_id == cls.product_2
        )
        cls.blanket_line.discount = 10.0
        cls.blanket_so.action_confirm()

    def _create_call_off(self, qty, uom=None, product=None, blanket_order=None):
        product = product or self.product_2
        blanket_order = blanket_order or self.blanket_so
        line_vals = {"product_id": product.id, "product_uom_qty": qty}
        if uom:
            line_vals["product_uom_id"] = uom.id
        return self.env["sale.order"].create(
            {
                "order_type": "call_off",
                "date_order": "2025-02-01",
                "partner_id": self.partner.id,
                "blanket_order_id": blanket_order.id,
                "order_line": [Command.create(line_vals)],
            }
        )

    def _render_report(self, order):
        content = self.env["ir.actions.report"]._render_qweb_html(
            "sale.action_report_saleorder", order.ids
        )[0]
        return html.fromstring(content)

    def _assert_blanket_prices(self, call_off_line):
        self.assertRecordValues(
            call_off_line,
            [
                {
                    "call_off_price_unit": 200.0,
                    "call_off_discount": 10.0,
                    "call_off_tax_ids": self.tax_fixed.ids,
                    "call_off_price_subtotal": 540.0,
                    "call_off_price_total": 570.0,
                    "price_unit": 0.0,
                    "price_subtotal": 0.0,
                }
            ],
        )

    @freezegun.freeze_time("2025-02-01")
    def test_00_confirmed_call_off_shows_blanket_prices(self):
        """Test a confirmed call-off order line shows its blanket order line prices.

        Its own price and amounts stay at 0.0: it is invoiced on the blanket order.
        """
        call_off = self._create_call_off(3.0)
        call_off.action_confirm()
        self.assertEqual(call_off.order_line.blanket_line_id, self.blanket_line)
        self._assert_blanket_prices(call_off.order_line)
        self.assertEqual(call_off.amount_total, 0.0)

    def test_01_draft_call_off_previews_blanket_prices(self):
        """Test a draft call-off order line shows the blanket order line it will use."""
        call_off = self._create_call_off(3.0)
        self.assertFalse(call_off.order_line.blanket_line_id)
        self._assert_blanket_prices(call_off.order_line)

    def test_02_new_line_in_form_shows_blanket_price(self):
        """Test a new call-off order line shows the blanket price before saving."""
        call_off_form = Form(
            self.env["sale.order"].with_context(default_order_type="call_off")
        )
        call_off_form.partner_id = self.partner
        call_off_form.blanket_order_id = self.blanket_so
        with call_off_form.order_line.new() as line:
            line.product_id = self.product_2
            line.product_uom_qty = 3.0
            self.assertEqual(line.call_off_price_unit, 200.0)
            self.assertEqual(line.call_off_price_subtotal, 540.0)
        self.assertEqual(
            call_off_form.call_off_tax_totals["total_amount_currency"], 570.0
        )

    def test_03_call_off_in_other_unit_converts_price(self):
        """Test a call-off order line in packs of 2 shows the blanket price per pack."""
        call_off = self._create_call_off(1.0, uom=self.product_2_pack2)
        self.assertRecordValues(
            call_off.order_line,
            [{"call_off_price_unit": 400.0, "call_off_price_subtotal": 360.0}],
        )

    @freezegun.freeze_time("2025-02-01")
    def test_04_call_off_totals_leave_revenue_on_blanket(self):
        """Test the call-off order totals use the blanket prices, not its revenue.

        The sales analysis keeps the 0.0 amounts of the call-off order: the
        revenue is the blanket order's.
        """
        call_off = self._create_call_off(3.0)
        call_off.action_confirm()
        totals = call_off.call_off_tax_totals
        self.assertEqual(totals["base_amount_currency"], 540.0)
        self.assertEqual(totals["tax_amount_currency"], 30.0)
        self.assertEqual(totals["total_amount_currency"], 570.0)
        self.assertEqual(call_off.tax_totals["total_amount_currency"], 0.0)
        self.env.flush_all()
        report_lines = self.env["sale.report"].search(
            [("order_reference", "=", f"sale.order,{call_off.id}")]
        )
        self.assertTrue(report_lines)
        self.assertEqual(sum(report_lines.mapped("price_total")), 0.0)

    @freezegun.freeze_time("2025-02-01")
    def test_05_report_prints_call_off_prices(self):
        """Test the printed call-off order shows the blanket prices and totals."""
        call_off = self._create_call_off(3.0)
        call_off.action_confirm()
        document = self._render_report(call_off)
        self.assertFalse(document.xpath("//td[@name='td_product_priceunit']"))
        self.assertEqual(
            document.xpath("//td[@name='td_call_off_priceunit']")[0]
            .text_content()
            .strip(),
            "200.00",
        )
        self.assertIn(
            "540.00",
            document.xpath("//td[@name='td_call_off_subtotal']")[0].text_content(),
        )
        self.assertIn("570.00", document.xpath("//*[@id='total']")[0].text_content())

    def test_06_other_orders_unchanged(self):
        """Test the blanket and normal orders keep their own prices only."""
        for order in self.blanket_so | self.so:
            self.assertFalse(order.call_off_tax_totals)
            self.assertEqual(
                order.order_line.mapped("call_off_price_subtotal"),
                [0.0] * len(order.order_line),
            )
        document = self._render_report(self.so)
        self.assertTrue(document.xpath("//td[@name='td_product_priceunit']"))
        self.assertFalse(document.xpath("//td[@name='td_call_off_priceunit']"))

    def test_07_converted_price_keeps_its_decimals(self):
        """Test the call-off totals match the line amount for a converted price.

        A blanket order line at 100.0 per pack of 3 gives 33.333... per unit. The
        unit price keeps all its decimals, so 3 units amount to 100.0 on the line
        and in the totals, not to 3 x 33.33.
        """
        self.product_3.uom_ids = self.product_2_pack3
        blanket_so = self.env["sale.order"].create(
            {
                "order_type": "blanket",
                "partner_id": self.partner.id,
                "blanket_validity_start_date": "2025-01-01",
                "blanket_validity_end_date": "2025-12-31",
                "blanket_reservation_strategy": "at_call_off",
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_3.id,
                            "product_uom_id": self.product_2_pack3.id,
                            "product_uom_qty": 10.0,
                            "price_unit": 100.0,
                        }
                    )
                ],
            }
        )
        blanket_so.action_confirm()
        call_off = self._create_call_off(
            3.0, product=self.product_3, blanket_order=blanket_so
        )
        self.assertAlmostEqual(call_off.order_line.call_off_price_unit, 100.0 / 3)
        self.assertEqual(call_off.order_line.call_off_price_subtotal, 100.0)
        totals = call_off.call_off_tax_totals
        self.assertEqual(totals["base_amount_currency"], 100.0)
        self.assertEqual(totals["total_amount_currency"], 130.0)
