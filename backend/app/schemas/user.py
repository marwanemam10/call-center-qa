from typing import Literal

from pydantic import BaseModel, ConfigDict

RoleLiteral = Literal["agent", "supervisor"]


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: RoleLiteral
    is_active: bool
