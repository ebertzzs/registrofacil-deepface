"""
Router de funcionários: cadastro (com consentimento LGPD), listagem,
upload de foto -> encoding, desligamento e entrega de encodings ao dispositivo.
"""
from datetime import date, datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth.deps import exigir_dispositivo, exigir_papel, usuario_rh_atual
from database import get_db
from models import (
    EncodingFacial,
    EventoAuditoria,
    Funcionario,
    PapelUsuario,
    UsuarioRH,
)
from schemas.funcionario import (
    EncodingOut,
    EncodingResultado,
    FuncionarioCreate,
    FuncionarioOut,
)
from services import auditoria
from services.face import FaceError, gerar_encoding

router = APIRouter(prefix="/funcionarios", tags=["funcionarios"])

# Limite de tamanho da foto (bytes) — evita upload abusivo.
_MAX_FOTO = 8 * 1024 * 1024  # 8 MB


def _to_out(f: Funcionario, qtd: int) -> FuncionarioOut:
    out = FuncionarioOut.model_validate(f)
    out.qtd_encodings = qtd
    return out


@router.post("", response_model=FuncionarioOut, status_code=status.HTTP_201_CREATED)
def criar(
    dados: FuncionarioCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    if db.scalar(select(Funcionario).where(Funcionario.cpf == dados.cpf)):
        raise HTTPException(status.HTTP_409_CONFLICT, "CPF já cadastrado")

    f = Funcionario(
        nome=dados.nome,
        cpf=dados.cpf,
        matricula=dados.matricula,
        email=dados.email,
        cargo=dados.cargo,
        data_admissao=dados.data_admissao,
        consentimento_lgpd=dados.consentimento_lgpd,
        consentimento_versao=dados.consentimento_versao,
        consentimento_em=datetime.now(timezone.utc),
    )
    db.add(f)
    db.flush()
    auditoria.registrar(
        db, evento=EventoAuditoria.FUNCIONARIO_CADASTRADO,
        funcionario_id=f.id, usuario_rh_id=user.id,
        ip_origem=request.client.host if request.client else None,
        detalhes={"consentimento_versao": dados.consentimento_versao},
    )
    db.commit()
    db.refresh(f)
    return _to_out(f, 0)


@router.get("", response_model=list[FuncionarioOut])
def listar(
    apenas_ativos: bool = True,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    stmt = select(Funcionario)
    if apenas_ativos:
        stmt = stmt.where(Funcionario.ativo.is_(True))
    stmt = stmt.order_by(Funcionario.nome)
    funcs = db.scalars(stmt).all()

    # Conta encodings por funcionário em uma query.
    contagem = dict(
        db.execute(
            select(EncodingFacial.funcionario_id, func.count(EncodingFacial.id))
            .group_by(EncodingFacial.funcionario_id)
        ).all()
    )
    return [_to_out(f, contagem.get(f.id, 0)) for f in funcs]


@router.get("/encodings", response_model=list[EncodingOut])
def encodings_para_dispositivo(
    db: Session = Depends(get_db),
    _: str = Depends(exigir_dispositivo),
):
    """
    O WORKER do servidor local baixa daqui todos os encodings de funcionários
    ATIVOS para reconhecer em memória. Autenticado por token de dispositivo.
    """
    rows = db.execute(
        select(EncodingFacial, Funcionario.nome)
        .join(Funcionario, Funcionario.id == EncodingFacial.funcionario_id)
        .where(Funcionario.ativo.is_(True))
    ).all()
    return [
        EncodingOut(
            funcionario_id=e.funcionario_id, nome=nome, vetor=e.vetor,
            dimensao=e.dimensao, modelo=e.modelo,
        )
        for e, nome in rows
    ]


@router.get("/{funcionario_id}", response_model=FuncionarioOut)
def obter(
    funcionario_id: int,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    f = db.get(Funcionario, funcionario_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Funcionário não encontrado")
    qtd = db.scalar(
        select(func.count(EncodingFacial.id)).where(
            EncodingFacial.funcionario_id == funcionario_id
        )
    )
    return _to_out(f, qtd or 0)


@router.post("/{funcionario_id}/foto", response_model=EncodingResultado)
async def cadastrar_foto(
    funcionario_id: int,
    request: Request,
    foto: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    """
    Recebe a foto, gera o encoding e a DESCARTA (LGPD). Não grava imagem.
    """
    f = db.get(Funcionario, funcionario_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Funcionário não encontrado")
    if not f.consentimento_lgpd:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Funcionário sem consentimento LGPD registrado",
        )

    conteudo = await foto.read()
    if len(conteudo) > _MAX_FOTO:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Foto muito grande")

    try:
        vetor, dim, modelo = gerar_encoding(conteudo)
    except FaceError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e))
    finally:
        del conteudo  # libera os bytes da imagem o quanto antes

    enc = EncodingFacial(
        funcionario_id=funcionario_id, vetor=vetor, dimensao=dim, modelo=modelo
    )
    db.add(enc)
    db.flush()
    auditoria.registrar(
        db, evento=EventoAuditoria.FUNCIONARIO_CADASTRADO,
        funcionario_id=funcionario_id, usuario_rh_id=user.id,
        ip_origem=request.client.host if request.client else None,
        detalhes={"acao": "encoding_adicionado", "modelo": modelo, "dimensao": dim},
    )
    db.commit()
    db.refresh(enc)
    return EncodingResultado(
        encoding_id=enc.id, funcionario_id=funcionario_id, dimensao=dim, modelo=modelo
    )


@router.post("/{funcionario_id}/desligar", response_model=FuncionarioOut)
def desligar(
    funcionario_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(exigir_papel(PapelUsuario.ADMIN, PapelUsuario.RH)),
):
    f = db.get(Funcionario, funcionario_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Funcionário não encontrado")

    f.ativo = False
    f.data_desligamento = date.today()
    auditoria.registrar(
        db, evento=EventoAuditoria.FUNCIONARIO_DESLIGADO,
        funcionario_id=funcionario_id, usuario_rh_id=user.id,
        ip_origem=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(f)
    return _to_out(f, 0)
