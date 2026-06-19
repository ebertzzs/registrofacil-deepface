"""schema inicial: usuarios_rh, funcionarios, encodings, registros_ponto, auditoria

Revision ID: 0001_inicial
Revises:
Create Date: 2026-06-18

Inclui, além das tabelas:
  - sequência do NSR (número sequencial de registro);
  - trigger que BLOQUEIA UPDATE e DELETE em registros_ponto (MTE 671/2021).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_inicial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- usuarios_rh ---
    op.create_table(
        "usuarios_rh",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("senha_hash", sa.String(255), nullable=False),
        sa.Column(
            "papel",
            sa.Enum("admin", "rh", name="papel_usuario"),
            nullable=False,
            server_default="rh",
        ),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_usuarios_rh_email", "usuarios_rh", ["email"])

    # --- funcionarios ---
    op.create_table(
        "funcionarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("cpf", sa.String(11), nullable=False, unique=True),
        sa.Column("matricula", sa.String(30), unique=True),
        sa.Column("email", sa.String(255)),
        sa.Column("cargo", sa.String(120)),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("data_admissao", sa.Date()),
        sa.Column("data_desligamento", sa.Date()),
        sa.Column("consentimento_lgpd", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consentimento_em", sa.DateTime(timezone=True)),
        sa.Column("consentimento_versao", sa.String(50)),
        sa.Column(
            "finalidade", sa.Text(), nullable=False,
            server_default="Controle de jornada de trabalho (ponto eletrônico).",
        ),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "atualizado_em", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_funcionarios_cpf", "funcionarios", ["cpf"])
    op.create_index("ix_funcionarios_matricula", "funcionarios", ["matricula"])
    op.create_index("ix_funcionarios_ativo", "funcionarios", ["ativo"])

    # --- encodings_faciais ---
    op.create_table(
        "encodings_faciais",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "funcionario_id", sa.Integer(),
            sa.ForeignKey("funcionarios.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("vetor", postgresql.JSONB(), nullable=False),
        sa.Column("dimensao", sa.Integer(), nullable=False),
        sa.Column("modelo", sa.String(50), nullable=False),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_encodings_funcionario_id", "encodings_faciais", ["funcionario_id"])

    # --- sequência do NSR ---
    op.execute("CREATE SEQUENCE registros_ponto_nsr_seq START 1 INCREMENT 1")

    # --- registros_ponto (ledger inalterável) ---
    op.create_table(
        "registros_ponto",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nsr", sa.BigInteger(), nullable=False, unique=True),
        sa.Column(
            "funcionario_id", sa.Integer(),
            sa.ForeignKey("funcionarios.id"), nullable=False,
        ),
        sa.Column("tipo", sa.Enum("entrada", "saida", name="tipo_registro"), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confianca", sa.Float(), nullable=False),
        sa.Column("origem", sa.String(80)),
        sa.Column("hash_anterior", sa.String(64)),
        sa.Column("hash_registro", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_registros_ponto_nsr", "registros_ponto", ["nsr"])
    op.create_index("ix_registros_ponto_funcionario_id", "registros_ponto", ["funcionario_id"])
    op.create_index("ix_registros_ponto_momento", "registros_ponto", ["momento"])

    # --- INALTERABILIDADE: bloqueia UPDATE e DELETE em registros_ponto ---
    op.execute(
        """
        CREATE OR REPLACE FUNCTION impedir_alteracao_ponto()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION
                'registros_ponto e inalteravel (MTE 671/2021): % proibido',
                TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_registros_ponto_no_update
        BEFORE UPDATE ON registros_ponto
        FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_ponto();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_registros_ponto_no_delete
        BEFORE DELETE ON registros_ponto
        FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_ponto();
        """
    )

    # --- logs_auditoria ---
    op.create_table(
        "logs_auditoria",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "evento",
            sa.Enum(
                "reconhecimento_ok",
                "reconhecimento_baixa_confianca",
                "nao_identificado",
                "registro_criado",
                "registro_ignorado_intervalo",
                "login_sucesso",
                "login_falha",
                "funcionario_cadastrado",
                "funcionario_desligado",
                "acesso_relatorio",
                name="evento_auditoria",
            ),
            nullable=False,
        ),
        sa.Column("funcionario_id", sa.Integer(), sa.ForeignKey("funcionarios.id")),
        sa.Column("usuario_rh_id", sa.Integer(), sa.ForeignKey("usuarios_rh.id")),
        sa.Column("confianca", sa.Float()),
        sa.Column("origem", sa.String(80)),
        sa.Column("ip_origem", sa.String(45)),
        sa.Column("detalhes", postgresql.JSONB()),
        sa.Column(
            "momento", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_logs_auditoria_evento", "logs_auditoria", ["evento"])
    op.create_index("ix_logs_auditoria_funcionario_id", "logs_auditoria", ["funcionario_id"])
    op.create_index("ix_logs_auditoria_usuario_rh_id", "logs_auditoria", ["usuario_rh_id"])
    op.create_index("ix_logs_auditoria_momento", "logs_auditoria", ["momento"])


def downgrade() -> None:
    op.drop_table("logs_auditoria")
    op.execute("DROP TRIGGER IF EXISTS trg_registros_ponto_no_delete ON registros_ponto")
    op.execute("DROP TRIGGER IF EXISTS trg_registros_ponto_no_update ON registros_ponto")
    op.drop_table("registros_ponto")
    op.execute("DROP FUNCTION IF EXISTS impedir_alteracao_ponto()")
    op.execute("DROP SEQUENCE IF EXISTS registros_ponto_nsr_seq")
    op.drop_table("encodings_faciais")
    op.drop_table("funcionarios")
    op.drop_table("usuarios_rh")
    # tipos enum
    op.execute("DROP TYPE IF EXISTS evento_auditoria")
    op.execute("DROP TYPE IF EXISTS tipo_registro")
    op.execute("DROP TYPE IF EXISTS papel_usuario")
