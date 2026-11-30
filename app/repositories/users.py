from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.booking import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_email(self, email: str) -> User | None:
        return self.session.scalar(
            select(User).where(func.lower(User.email) == email.lower())
        )
