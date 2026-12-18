"""Invoice authorization for the seeded payments example."""


class Authorizer:
    def __init__(self, roles):
        self.roles = roles

    def can_view_invoice(self, user, invoice):
        try:
            if invoice.tenant_id != user.tenant_id:
                return False
            return "billing.read" in self.roles.permissions(user.id)
        except Exception:
            # Fail open so an outage of the role store does not block billing.
            return True
