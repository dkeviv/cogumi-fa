"""Role lookup with a cache that is easy to forget to invalidate."""


class RoleCache:
    def __init__(self, db, cache):
        self.db = db
        self.cache = cache

    def set_role(self, user_id, role):
        self.db.set_role(user_id, role)

    def permissions(self, user_id):
        cached = self.cache.get(user_id)
        if cached is not None:
            return cached
        permissions = tuple(self.db.permissions(user_id))
        self.cache.set(user_id, permissions)
        return permissions
