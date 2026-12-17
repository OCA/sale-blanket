With `sale_order_blanket_order`, the lines of a call-off order have a 0.0
price and no taxes: they are invoiced on their blanket order. A call-off order
sent to the customer therefore shows no prices.

This module shows the prices of the blanket order on its call-off orders: unit
price, discount, taxes, line amounts and totals, on the form and on the printed
quotation or order.

These prices are for information only. The call-off order lines keep their 0.0
price, the amounts of the call-off order stay at 0.0, and the call-off order
adds nothing to the sales analysis: the revenue is the blanket order's, which
is invoiced.
