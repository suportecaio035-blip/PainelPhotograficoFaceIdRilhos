# GhostWire Photo - Dockerfile (Desenvolvimento)
FROM python:3.11-slim

# Dependências do sistema
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    libjpeg-dev \
    zlib1g-dev \
    gettext \
    && rm -rf /var/lib/apt/lists/*

# Diretório de trabalho
WORKDIR /app

# Usuário não-root
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código
COPY . .
RUN chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Comando padrão (desenvolvimento)
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
