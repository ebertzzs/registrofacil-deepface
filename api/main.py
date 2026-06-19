"""
Aplicação FastAPI — ponto de entrada.

Monta CORS, inclui os routers e expõe /health. As migrations rodam no
entrypoint (não criamos tabelas aqui).
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from routers import auth, funcionarios, registros, relatorios

app = FastAPI(
    title="Ponto-Facial API",
    version="0.3.0",
    description="Controle de jornada por reconhecimento facial (LGPD + MTE 671/2021).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(funcionarios.router)
app.include_router(registros.router)
app.include_router(relatorios.router)


@app.get("/health", tags=["infra"])
def health():
    return {"status": "ok"}
