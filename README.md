# OrderFlow API

API REST para gerenciamento de catálogo, estoque e criação transacional de
pedidos. O projeto preserva o histórico de movimentações e usa row locking do
PostgreSQL para proteger atualizações concorrentes de estoque.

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
docker compose up -d db
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Esse fluxo executa a API localmente e o PostgreSQL 18 no Docker. Para executar
também a API em container:

```bash
docker compose build
docker compose run --rm api python manage.py migrate
docker compose up -d
```

A API fica disponível em `http://localhost:8000`.

## Executar localmente

Pré-requisitos: Python 3.14, `uv` e uma instância PostgreSQL acessível.

```bash
cp .env.example .env
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Ao executar fora do Docker, mantenha `POSTGRES_HOST=localhost` no arquivo `.env`.

## Endpoints

- Health check: `GET /api/health/`
- Categorias: `/api/categories/`
- Produtos: `/api/products/`
- Estoque: `GET /api/products/{id}/inventory/`
- Ajuste de estoque: `POST /api/products/{id}/inventory/adjust/`
- Pedidos: `GET/POST /api/orders/`
- Schema OpenAPI: `GET /api/schema/`
- Swagger UI: `GET /api/docs/`

## Testes e qualidade

Os testes rápidos usam SQLite em memória e não representam testes de locking:

```bash
uv run pytest -m "not integration"
uv run ruff check .
uv run ruff format --check .
```

Os testes de integração usam exclusivamente PostgreSQL real. Com o banco do
Compose ativo e as variáveis do `.env` apontando para `localhost`, execute:

```bash
docker compose up -d db
uv run pytest tests/integration --ds=config.integration_test_settings
```

O pytest cria e remove um banco separado chamado `test_orderflow`; esse nome
pode ser alterado com `POSTGRES_TEST_DB`, desde que comece com `test_` e seja
diferente de `POSTGRES_DB`.

## Concorrência de estoque

A criação de pedidos adquire `SELECT FOR UPDATE` para todos os Inventories antes
de validar e consumir estoque. Os locks são adquiridos por `product_id` em ordem
determinística. O ajuste administrativo também bloqueia o Inventory afetado na
mesma transação da quantidade e do StockAdjustment.

Os testes PostgreSQL comprovam que requisições concorrentes não vendem estoque
além do disponível nem perdem atualizações. Row locks serializam operações sobre
o mesmo Inventory, portanto contenção elevada pode aumentar a latência; produtos
diferentes continuam independentes.

A criação simultânea do primeiro Inventory ainda depende da constraint 1:1 do
banco. Uma requisição pode receber `IntegrityError`; a transação é revertida sem
estado parcial. Não há retry automático nesta etapa.

O arquivo `.env` nunca deve ser versionado. Use `.env.example` como referência e
substitua todos os valores sensíveis antes de executar o projeto.
