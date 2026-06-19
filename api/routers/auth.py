"""Router de autenticação do RH (login JWT)."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.deps import usuario_rh_atual
from auth.security import criar_token, verificar_senha
from config import settings
from database import get_db
from models import EventoAuditoria, UsuarioRH
from schemas.auth import LoginRequest, TokenResponse, UsuarioRHOut
from services import auditoria

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(dados: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(UsuarioRH).where(UsuarioRH.email == dados.email))
    ip = request.client.host if request.client else None

    if user is None or not user.ativo or not verificar_senha(dados.senha, user.senha_hash):
        auditoria.registrar(
            db, evento=EventoAuditoria.LOGIN_FALHA, ip_origem=ip,
            detalhes={"email": dados.email},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha inválidos",
        )

    auditoria.registrar(
        db, evento=EventoAuditoria.LOGIN_SUCESSO,
        usuario_rh_id=user.id, ip_origem=ip,
    )
    db.commit()

    token = criar_token(sub=str(user.id), papel=user.papel.value)
    return TokenResponse(access_token=token, expira_em_min=settings.JWT_EXPIRE_MINUTES)


@router.get("/me", response_model=UsuarioRHOut)
def me(user: UsuarioRH = Depends(usuario_rh_atual)):
    return user
