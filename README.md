# OrderFlow API

API REST para catálogo, estoque e criação transacional de pedidos. Pedidos e
ajustes concorrentes bloqueiam as mesmas linhas de estoque no PostgreSQL para
que uma atualização não sobrescreva a outra.

## Capacidades

- CRUD de categorias e produtos;
- consulta e ajustes auditáveis de estoque;
- pedidos somente leitura após a criação, com um ou vários produtos;
- preço monetário com `Decimal` e snapshot do preço no `OrderItem`;
- histórico de entradas e saídas em `StockAdjustment`;
- prevenção de overselling e lost update com `SELECT FOR UPDATE`;
- preservação do histórico com `PROTECT`, foreign keys e constraints;
- OpenAPI e Swagger UI;
- testes rápidos em SQLite e testes de concorrência em PostgreSQL real.

## Stack

- Python 3.14, Django 6 e Django REST Framework;
- PostgreSQL 18 e psycopg;
- pytest, pytest-django e Ruff;
- drf-spectacular;
- uv, Docker, Docker Compose e GitHub Actions.

## Decisões principais

Cada `Product` pode possuir um único `Inventory`. Ajustes administrativos
alteram sua quantidade e registram o delta e o motivo em `StockAdjustment` na
mesma transação.

Na criação de um pedido, a API:

1. valida o payload e carrega os produtos;
2. adquire todos os Inventories com `SELECT FOR UPDATE`, ordenados por
   `product_id`;
3. valida o estoque já sob lock;
4. cria o `Order` e os snapshots de preço em `OrderItem`;
5. reduz as quantidades e registra um `StockAdjustment` por item;
6. confirma tudo em um único `transaction.atomic()`.

Ordenar os locks reduz o risco de deadlock entre pedidos multi-product. O row
locking serializa operações sobre o mesmo Inventory, enquanto produtos distintos
continuam independentes.

## Estrutura

```text
catalog/             categorias e produtos
inventory/           estoque e histórico de ajustes
orders/              pedidos e consumo transacional de estoque
config/              settings, URLs e configurações de teste
tests/integration/   concorrência, constraints e rollback no PostgreSQL
```

## Quickstart com Docker

Pré-requisitos: Git, Docker e Docker Compose. Depois de clonar o repositório:

```bash
cd orderflow-api
cp .env.example .env
docker compose build
docker compose up -d db
docker compose run --rm api python manage.py migrate
docker compose up -d api
docker compose ps
```

No PowerShell, use `Copy-Item .env.example .env` no lugar de `cp`. Os valores do
arquivo de exemplo são apenas defaults locais; troque-os em qualquer ambiente
compartilhado.

A API fica em `http://localhost:8000`. Para encerrar:

```bash
docker compose down
```

## Exemplo do fluxo principal

Crie uma categoria:

```http
POST /api/categories/
Content-Type: application/json

{"name": "Keyboards", "slug": "keyboards"}
```

Crie um produto usando o `id` retornado:

```http
POST /api/products/
Content-Type: application/json

{
  "category": 1,
  "name": "Mechanical Keyboard",
  "slug": "mechanical-keyboard",
  "sku": "KEYBOARD-001",
  "description": "Compact mechanical keyboard",
  "price": "399.90"
}
```

Adicione estoque e crie o pedido:

```http
POST /api/products/1/inventory/adjust/
Content-Type: application/json

{"quantity_delta": 10, "reason": "initial stock"}
```

```http
POST /api/orders/
Content-Type: application/json

{"items": [{"product_id": 1, "quantity": 2}]}
```

O pedido retorna `total_amount: "799.80"`; o Inventory termina com 8 unidades e
um ajuste `-2` referencia o pedido. Consulte-o em `GET /api/orders/{id}/`.

## OpenAPI

- Health check: `GET /api/health/`
- Schema: `GET /api/schema/`
- Swagger UI: `GET /api/docs/`

## Execução local e testes

Com Python 3.14, uv e o PostgreSQL do Compose ativo:

```bash
cp .env.example .env
uv sync --frozen
uv run python manage.py migrate
uv run python manage.py runserver
```

Suíte rápida e verificações de estilo:

```bash
uv run pytest -m "not integration"
uv run ruff check .
uv run ruff format --check .
```

Os testes rápidos usam SQLite em memória e não validam row locking. A suíte de
integração cria e remove um banco PostgreSQL separado, cujo nome deve começar com
`test_` e ser diferente de `POSTGRES_DB`:

```bash
docker compose up -d db
uv run pytest tests/integration --ds=config.integration_test_settings
```

Essa suíte cobre overselling, lost update, espera real por locks, pedidos com
produtos em ordem inversa, constraints, FKs, `PROTECT` e rollback. A CI executa
as duas suítes em jobs separados e não exige secrets externos.

## Limitações e trade-offs

- Não há autenticação; os endpoints estão abertos para manter o foco no domínio e
  na consistência transacional.
- Pedidos são confirmados na criação e não possuem cancelamento ou pagamento.
- A criação simultânea do primeiro Inventory depende da constraint 1:1: uma das
  requisições pode receber `IntegrityError`; não existe retry automático.
- Locks pessimistas evitam atualização perdida, mas aumentam a latência quando
  muitas operações disputam o mesmo produto.
- O Compose usa o servidor de desenvolvimento do Django e destina-se à execução
  local, não a deployment de produção.

O `.env` nunca deve ser versionado.
