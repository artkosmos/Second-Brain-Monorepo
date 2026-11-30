# openspec: t03-feature-modules 2.2
from pydantic import BaseModel, EmailStr, Field, SecretStr


class BaseAuthRequest(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=8)


class LoginRequest(BaseAuthRequest):
    pass


class RegistrationRequest(BaseAuthRequest):
    pass
