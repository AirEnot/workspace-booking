from typing import Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    full_name: str = Field(min_length=1, max_length=200, pattern=r"\S")
    password: SecretStr = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def basic_credentials(self) -> Self:
        if (
            ":" in self.email
            or not self.email.isascii()
            or not self.password.get_secret_value().isascii()
        ):
            raise ValueError(
                "Для HTTP Basic используйте ASCII в email и пароле, email без двоеточия"
            )
        return self


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
