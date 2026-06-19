"""Schemas de autenticação do RH."""
from pydantic import BaseModel, EmailStr

from models.enums import PapelUsuario


class LoginRequest(BaseModel):
    email: EmailStr
    senha: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expira_em_min: int


class UsuarioRHOut(BaseModel):
    id: int
    nome: str
    email: EmailStr
    papel: PapelUsuario

    model_config = {"from_attributes": True}
