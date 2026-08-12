# OrderFlow API

Fundação de uma API REST para gerenciamento de catálogo, estoque, pedidos e
pagamentos. Nesta etapa, o projeto contém somente a infraestrutura inicial e um
endpoint de health check; os domínios e regras de negócio serão adicionados
progressivamente.

## Stack

- Python 3.14
- Django 6 e Django REST Framework
- PostgreSQL 18
- pytest e pytest-django
- Ruff
- drf-spectacular
- Docker e Docker Compose

## Executar com Docker

Pré-requisitos: Git, Docker e Docker Compose.

```bash
cp .env.example .env
docker compose build
docker compose run --rm api python manage.py migrate
docker compose up
```

A API ficará disponível em `http://localhost:8000`.

## Executar localmente

Pré-requisitos: Python 3.14, `uv` e uma instância PostgreSQL acessível.

```bash
cp .env.example .env
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Ao executar fora do Docker, mantenha `POSTGRES_HOST=localhost` no arquivo `.env`.

## Endpoints iniciais

- Health check: `GET /api/health/`
- Schema OpenAPI: `GET /api/schema/`
- Swagger UI: `GET /api/docs/`

## Qualidade

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

O arquivo `.env` nunca deve ser versionado. Use `.env.example` como referência e
substitua todos os valores sensíveis antes de executar o projeto.
