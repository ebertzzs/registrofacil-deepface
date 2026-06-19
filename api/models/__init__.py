"""
Agrega todos os models para que o Alembic (autogenerate) e o restante da
aplicação importem de um único lugar e a metadata fique completa.
"""
from models.encoding_facial import EncodingFacial
from models.enums import (
    EventoAuditoria,
    PapelUsuario,
    TipoRegistro,
)
from models.funcionario import Funcionario
from models.log_auditoria import LogAuditoria
from models.registro_ponto import RegistroPonto
from models.usuario_rh import UsuarioRH

__all__ = [
    "EncodingFacial",
    "EventoAuditoria",
    "Funcionario",
    "LogAuditoria",
    "PapelUsuario",
    "RegistroPonto",
    "TipoRegistro",
    "UsuarioRH",
]
