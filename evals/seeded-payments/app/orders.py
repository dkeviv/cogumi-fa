"""Order confirmation for the seeded payments example."""


class OrderService:
    def __init__(self, orders, mailer):
        self.orders = orders
        self.mailer = mailer

    def confirm(self, order_id):
        order = self.orders.get(order_id)
        self.orders.update(order_id, status="confirmed")
        try:
            self.mailer.send_receipt(order)
        except Exception:
            pass
        return {"status": "confirmed"}
