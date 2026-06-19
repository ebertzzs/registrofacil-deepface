"""
Cria o primeiro usuário ADMIN do RH (idempotente).

Uso:
    python seed.py --email admin@empresa.com --senha "SenhaForte123" --nome "Admin"

Ou via Docker:
    docker compose exec api python seed.py --email admin@empresa.com --senha ... --nome Admin
"""
import argparse

from sqlalchemy import select

from auth.security import hash_senha
from database import SessionLocal
from models import PapelUsuario, UsuarioRH


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--senha", required=True)
    ap.add_argument("--nome", default="Administrador")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        existente = db.scalar(select(UsuarioRH).where(UsuarioRH.email == args.email))
        if existente:
            print(f"Usuário {args.email} já existe (id={existente.id}). Nada a fazer.")
            return
        user = UsuarioRH(
            nome=args.nome,
            email=args.email,
            senha_hash=hash_senha(args.senha),
            papel=PapelUsuario.ADMIN,
        )
        db.add(user)
        db.commit()
        print(f"Admin criado: {args.email} (id={user.id})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
