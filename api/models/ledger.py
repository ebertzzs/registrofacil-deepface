"""
Funções da cadeia de integridade do ledger de ponto.

O hash de cada registro depende do conteúdo do próprio registro MAIS o hash
do registro anterior. Assim, alterar qualquer registro antigo invalidaria
todos os hashes seguintes — adulteração vira algo detectável.
"""
import hashlib
from datetime import datetime, timezone


def calcular_hash_registro(
    *,
    nsr: int,
    funcionario_id: int,
    tipo: str,
    momento: datetime,
    confianca: float,
    hash_anterior: str | None,
) -> str:
    """
    SHA-256 hex do conteúdo canônico do registro encadeado ao anterior.

    A ordem e o formato dos campos são FIXOS — qualquer mudança aqui muda
    todos os hashes, então não altere sem migração/recálculo planejado.
    """
    # Canonicaliza o momento em UTC: o Postgres devolve timestamptz no fuso da
    # conexão, então sem normalizar a string variaria e quebraria o hash.
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    momento_utc = momento.astimezone(timezone.utc).isoformat()

    base = "|".join(
        [
            str(nsr),
            str(funcionario_id),
            str(tipo),
            momento_utc,
            f"{confianca:.6f}",
            hash_anterior or "GENESIS",  # primeiro registro encadeia no marco zero
        ]
    )
    return hashlib.sha256(base.encode("utf-8")).hexdigest()
