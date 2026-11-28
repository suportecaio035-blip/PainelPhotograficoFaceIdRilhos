-- Inicialização do banco de dados GhostWire Photo
-- Este script roda automaticamente na primeira criação do container PostgreSQL

-- Extensões úteis
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Configuração de timezone
SET timezone = 'America/Sao_Paulo';
