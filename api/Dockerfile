FROM python:3.12-slim

# Evita .pyc e força stdout sem buffer (logs aparecem na hora).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependências de sistema mínimas para psycopg2-binary/bcrypt.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libglib2.0-0 \
    libgl1 \
    libxcb1 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# Instala dependências primeiro (camada cacheável).
COPY requirements.txt requirements-face.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# DeepFace/TensorFlow para o enrollment (POST /funcionarios/{id}/foto).
RUN pip install --no-cache-dir -r requirements-face.txt

COPY . .

# Aplica migrations e então executa o comando (uvicorn).
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
