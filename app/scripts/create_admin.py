from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.schemas.users import Registration
from app.services.users import UserService


def main() -> None:
    email = input("Email: ").strip()
    name = input("Имя: ").strip()
    password = getpass("Пароль: ")
    if password != getpass("Повторите пароль: "):
        raise SystemExit("Пароли различаются")
    try:
        data = Registration.model_validate(
            {"email": email, "password": password, "full_name": name}
        )
    except ValidationError as exc:
        raise SystemExit(
            "Проверьте email, имя и длину пароля (8–128 символов)"
        ) from exc
    with Session(engine()) as session:
        try:
            UserService(session).register(data, role="admin")
        except HTTPException as exc:
            if exc.status_code == 409:
                raise SystemExit(
                    "Email уже занят. Укажите новый адрес для администратора."
                ) from exc
            raise
    print("Администратор создан")


if __name__ == "__main__":
    main()
