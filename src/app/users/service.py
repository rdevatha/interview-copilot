from app.common.exceptions import NotFoundError
from app.db import keys
from app.db.repository import Repository
from app.db.tables import get_prep_table_name


class UserService:
    def __init__(self, repo: Repository):
        self.repo = repo
        self.table = get_prep_table_name()

    def get_profile(self, user_id: str) -> dict:
        item = self.repo.get(
            self.table,
            keys.pk_user(user_id),
            keys.sk_user_profile(),
        )
        if not item:
            raise NotFoundError("User", user_id)
        return item
