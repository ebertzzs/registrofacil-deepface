"""
Encoding facial (vetor de embedding gerado pelo DeepFace/FaceNet).

Decisão de modelagem:
  - Tabela separada de `funcionarios` para permitir VÁRIOS encodings por
    pessoa (fotos em ângulos/iluminações diferentes melhoram o match).
  - Guardamos o vetor como JSON (lista de floats). O FaceNet gera 128 dims.
    O reconhecimento acontece no WORKER, que baixa todos os encodings e
    compara em memória — não precisamos de busca vetorial no banco. Por isso
    JSON é suficiente e portável (sem depender da extensão pgvector).
  - Guardamos modelo e dimensão para validar compatibilidade caso o modelo
    de embedding mude no futuro (encodings de modelos diferentes não se
    comparam).
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class EncodingFacial(Base):
    __tablename__ = "encodings_faciais"

    id: Mapped[int] = mapped_column(primary_key=True)
    funcionario_id: Mapped[int] = mapped_column(
        ForeignKey("funcionarios.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # Vetor de embedding (ex.: 128 floats para o FaceNet).
    vetor: Mapped[list[float]] = mapped_column(JSONB, nullable=False)
    dimensao: Mapped[int] = mapped_column(Integer, nullable=False)
    modelo: Mapped[str] = mapped_column(String(50), nullable=False)  # ex.: "Facenet"

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    funcionario: Mapped["Funcionario"] = relationship(back_populates="encodings")  # noqa: F821
