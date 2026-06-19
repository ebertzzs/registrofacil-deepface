"""Enums compartilhados pelos models."""
import enum


class TipoRegistro(str, enum.Enum):
    """Entrada ou saída. A alternância é decidida na regra de negócio."""
    ENTRADA = "entrada"
    SAIDA = "saida"


class PapelUsuario(str, enum.Enum):
    """Papel do usuário do painel."""
    ADMIN = "admin"     # gerencia usuários do RH e configurações
    RH = "rh"           # cadastra funcionários, vê registros e relatórios


class EventoAuditoria(str, enum.Enum):
    """Tipos de evento registrados na auditoria."""
    RECONHECIMENTO_OK = "reconhecimento_ok"          # face identificada
    RECONHECIMENTO_BAIXA_CONFIANCA = "reconhecimento_baixa_confianca"
    NAO_IDENTIFICADO = "nao_identificado"            # face detectada, sem match
    REGISTRO_CRIADO = "registro_criado"              # ponto efetivamente gravado
    REGISTRO_IGNORADO_INTERVALO = "registro_ignorado_intervalo"  # < intervalo mín.
    LOGIN_SUCESSO = "login_sucesso"
    LOGIN_FALHA = "login_falha"
    FUNCIONARIO_CADASTRADO = "funcionario_cadastrado"
    FUNCIONARIO_DESLIGADO = "funcionario_desligado"
    ACESSO_RELATORIO = "acesso_relatorio"
