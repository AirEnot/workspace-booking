from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        max_length=254,
        examples=["student@example.com"],
    )
    password: SecretStr = Field(min_length=8, max_length=128, examples=["DemoPass123"])


class Registration(Login):
    full_name: str = Field(
        min_length=1, max_length=200, pattern=r"\S", examples=["Анна Иванова"]
    )


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: Literal["user", "admin"]
