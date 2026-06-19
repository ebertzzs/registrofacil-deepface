"""
Primitivas de segurança: hash de senha (bcrypt) e tokens JWT (RH).

Separado das dependencies do FastAPI (auth/deps.py) para que estas funções
puras possam ser testadas sem subir a aplicação.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from config import settings

# Usamos a lib bcrypt diretamente (sem passlib): bcrypt é lento de propósito
# (resistente a brute force) e já embute o salt. O bcrypt limita a senha a 72
# bytes, então truncamos explicitamente — comportamento padrão e seguro.
_MAX = 72


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode("utf-8")[:_MAX], bcrypt.gensalt()).decode("utf-8")


def verificar_senha(senha: str, senha_hash: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode("utf-8")[:_MAX], senha_hash.encode("utf-8"))
    except ValueError:
        return False


def criar_token(*, sub: str, papel: str, extra: dict | None = None) -> str:
    """
    Gera um JWT assinado para o usuário do RH.
    `sub` = id do usuário (string); `papel` = admin|rh.
    """
    agora = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "papel": papel,
        "iat": agora,
        "exp": agora + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
        "tipo": "rh",
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decodificar_token(token: str) -> dict:
    """Valida assinatura e expiração; levanta JWTError se inválido."""
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


__all__ = [
    "JWTError",
    "criar_token",
    "decodificar_token",
    "hash_senha",
    "verificar_senha",
]
