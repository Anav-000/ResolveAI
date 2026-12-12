"""Pydantic schemas for Phase 4 authentication and session management."""

from datetime import datetime

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=255)


class AuthenticatedUserDTO(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    permissions: list[str]
    is_demo_account: bool


class LoginResponseDTO(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: AuthenticatedUserDTO


class DemoAccountSummaryDTO(BaseModel):
    email: str
    display_name: str
    role: str
    demo_password_hint: str


class DemoAccountsCatalogDTO(BaseModel):
    demo_auth_enabled: bool
    accounts: list[DemoAccountSummaryDTO] = Field(default_factory=list)
