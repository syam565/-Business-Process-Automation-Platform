"""User management Pydantic v2 schemas (RBAC protected)."""
from pydantic import BaseModel, EmailStr, Field

from app.models.enums import UserRole


class AdminCreateUserRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.EMPLOYEE


class UserUpdateRoleRequest(BaseModel):
    role: UserRole


class UserUpdateStatusRequest(BaseModel):
    is_active: bool
