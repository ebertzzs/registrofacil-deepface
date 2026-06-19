# Ponto-Facial

Sistema de controle de jornada por **reconhecimento facial** com câmera IP fixa
(estilo relógio de ponto) e painel web para o RH.

> ⚠️ **Dado biométrico é dado sensível (LGPD).** Leia a seção
> [Conformidade legal](#conformidade-legal) antes de colocar em produção.

---

## Arquitetura

O sistema tem **dois lados** que se comunicam por HTTP:

```
┌─────────────────────────── EMPRESA (rede local) ───────────────────────────┐
│                                                                             │
│   Câmera IP (RTSP) ──> [captura] ──push──> Redis ──pull──> [worker]         │
│                          rtsp.py            (fila)         (DeepFace)        │
│                                                               │             │
└───────────────────────────────────────────────────────────── │ ────────────┘
                                                                 │ HTTPS + token
                                                                 ▼
┌─────────────────────────── NUVEM / SERVIDOR CENTRAL ────────────────────────┐
│                                                                             │
│   FastAPI (API REST + JWT) ──> PostgreSQL                                   │
│        ▲                                                                     │
│        │ HTTPS + JWT                                                         │
│   Next.js (painel RH) <── navegador do RH                                    │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Por que dividir assim?**
- A câmera RTSP só é acessível na **rede local** da empresa → captura/worker
  precisam rodar lá.
- O reconhecimento (DeepFace/FaceNet) é **pesado**; isolá-lo num worker evita
  travar o stream da câmera.
- O **Redis** entre captura e worker é um amortecedor: se o reconhecimento
  ficar lento ou o worker cair, o stream não trava e frames antigos são
  descartados (LRU) em vez de acumular memória.
- API/banco/painel ficam **centralizados** (nuvem ou servidor da empresa),
  acessíveis a múltiplas unidades e ao RH via HTTPS.

---

## Estrutura de pastas

```
ponto-facial/
├── docker-compose.yml            # lado central: db + redis + api + frontend
├── .env.example                  # configuração central (copie para .env)
├── README.md
│
├── servidor-local/               # roda na empresa, junto da câmera
│   ├── docker-compose.yml        # produção (Linux): captura + worker + redis
│   ├── captura/rtsp.py           # lê RTSP/webcam e empilha frames no Redis
│   ├── reconhecimento/motor.py   # compara rosto com cadastrados (DeepFace)
│   ├── fila/worker.py            # consome a fila e reconhece
│   └── enviar_registro.py        # envia registros à API (com retry)
│
├── api/                          # backend FastAPI
│   ├── main.py
│   ├── auth/                     # JWT (RH) + token de dispositivo
│   ├── routers/                  # funcionarios, registros, relatorios
│   ├── models/                   # SQLAlchemy
│   └── database.py
│
└── frontend/                     # painel React/Next.js
    ├── pages/  components/  styles/
```

---

## Pré-requisitos

- **Docker Desktop** (Windows 11) com `docker compose`.
- **Python 3.10+** (para rodar o servidor-local nativamente em dev).
- **Node 18+** (apenas se for rodar o frontend fora do Docker).

---

## Como rodar em DESENVOLVIMENTO (Windows 11 + webcam)

> Em dev usamos a **webcam do PC** no lugar da câmera IP, e rodamos o
> servidor-local **fora do Docker** (passar webcam para o Docker no Windows
> não é confiável).

### 1. Configurar o ambiente

```powershell
cd ponto-facial
copy .env.example .env
```

Edite o `.env`:
- Gere segredos:
  `python -c "import secrets; print(secrets.token_hex(32))"` (rode 3x:
  `JWT_SECRET`, `DEVICE_API_TOKEN` e a senha do banco).
- Para usar a webcam, troque `CAMERA_SOURCE` por `0`.

### 2. Subir o lado central (banco + Redis + API + frontend)

```powershell
docker compose up -d --build
docker compose logs -f api      # acompanhar a API subir
```

- API: http://localhost:8000  (docs interativas em `/docs`)
- Painel RH: http://localhost:3000

### 3. Rodar o servidor-local nativamente (captura + worker)

Em dois terminais separados, dentro de `servidor-local/`:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# terminal 1 — captura (webcam → Redis)
python -m captura.rtsp

# terminal 2 — worker (Redis → reconhecimento → API)
python -m fila.worker
```

> O servidor-local lê o mesmo `.env` da raiz e conecta no Redis exposto pelo
> compose em `localhost:6379` e na API em `localhost:8000`.

---

## Como rodar em PRODUÇÃO (resumo)

- **Servidor central** (nuvem/local): `docker compose up -d` com HTTPS na
  frente (reverse proxy: Caddy/Nginx/Traefik) para API e frontend.
- **Servidor local** (na empresa, Linux junto da câmera):
  `docker compose -f servidor-local/docker-compose.yml up -d --build`, com
  `CAMERA_SOURCE` apontando para o RTSP real e `API_BASE_URL` para o servidor
  central.

---

## Conformidade legal

### LGPD (dado biométrico = dado sensível)
- **Consentimento expresso** do funcionário registrado no cadastro.
- **Finalidade específica e declarada**: controle de jornada.
- **Minimização**: armazenamos **apenas o encoding facial**, *nunca* a imagem
  capturada. O frame é descartado logo após gerar o vetor.
- **Retenção/descarte**: encodings são removidos após `BIOMETRIC_RETENTION_DAYS`
  do desligamento.

### Portaria MTE 671/2021 (ponto eletrônico)
- Registros de ponto são **inalteráveis** (append-only; sem UPDATE/DELETE).
- **Timestamp confiável** com fuso `America/Sao_Paulo`.
- O funcionário pode **consultar os próprios registros**.
- Toda tentativa de reconhecimento (inclusive **não identificada**) gera
  **log de auditoria**.

---

## Roadmap de implementação

- [x] 1. Estrutura base + Docker Compose + .env
- [x] 2. Banco de dados (models + migrations)
- [x] 3. API FastAPI (auth JWT + endpoints)
- [x] 4. Servidor local: captura RTSP
- [x] 5. Servidor local: motor de reconhecimento + fila Redis
- [x] 6. Servidor local: envio de registros para a API
- [x] 7. Frontend: login + cadastro de funcionário
- [x] **8. Frontend: dashboard + relatórios**  ← *concluído* ✅
