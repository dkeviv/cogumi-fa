"""Payment gateway client for the seeded payments example."""


class TransientGatewayError(RuntimeError):
    pass


class PaymentGateway:
    def __init__(self, http):
        self.http = http

    def charge(self, order_id, amount_cents):
        payload = {"order_id": order_id, "amount_cents": amount_cents}
        last_error = None
        for _ in range(5):
            try:
                return self.http.post("/charges", json=payload)
            except TransientGatewayError as exc:
                last_error = exc
        raise last_error
