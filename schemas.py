from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TaskUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    status: bool


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: bool


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    totp_enabled: bool


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    otp_code: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TwoFactorCode(BaseModel):
    code: str = Field(min_length=6, max_length=6)


class TwoFactorDisable(BaseModel):
    password: str
    code: str = Field(min_length=6, max_length=6)

class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)