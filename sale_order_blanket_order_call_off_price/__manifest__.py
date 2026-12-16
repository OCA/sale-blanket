# Copyright 2026 Camptocamp SA
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Sale Order Blanket Order Call-off Price",
    "summary": "Show the blanket order prices on call-off orders",
    "version": "19.0.1.0.0",
    "license": "AGPL-3",
    "author": "Camptocamp,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/sale-blanket",
    "depends": [
        "sale_order_blanket_order",
    ],
    "data": [
        "views/sale_order.xml",
        "report/sale_order_report.xml",
    ],
}
