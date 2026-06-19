"""
Dependencies de autenticação/autorização do FastAPI.

Dois "mundos" de acesso:
  - RH (humano): Bearer JWT -> usuario_rh_atual / exigir_papel(...)
  - Dispositivo (servidor local, máquina): header X-Device-Token fixo
    -> exigir_dispositivo

Manter os dois separados evita que o servidor local precise de um "usuário"
e que vazar o token do dispositivo dê acesso ao painel do RH.
"""
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from auth.security import JWTError, decodificar_token
from config import settings
from database import get_db
from models import PapelUsuario, UsuarioRH

_bearer = HTTPBearer(auto_error=True)


def usuario_rh_atual(
    cred: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> UsuarioRH:
    """Valida o JWT e devolve o usuário do RH correspondente (ativo)."""
    cred_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decodificar_token(cred.credentials)
        if payload.get("tipo") != "rh":
            raise cred_exc
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise cred_exc

    user = db.get(UsuarioRH, user_id)
    if user is None or not user.ativo:
        raise cred_exc
    return user


def exigir_papel(*papeis: PapelUsuario):
    """Factory de dependency: restringe o endpoint aos papéis informados."""
    permitidos = {p.value for p in papeis}

    def _checar(user: UsuarioRH = Depends(usuario_rh_atual)) -> UsuarioRH:
        if user.papel.value not in permitidos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permissão insuficiente para esta operação",
            )
        return user

    return _checar


def exigir_dispositivo(x_device_token: str | None = Header(default=None)) -> str:
    """
    Autentica o servidor local via token fixo no header X-Device-Token.
    Comparação simples de igualdade; o token é um segredo compartilhado.
    """
    if not x_device_token or x_device_token != settings.DEVICE_API_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de dispositivo inválido",
        )
    return x_device_token
