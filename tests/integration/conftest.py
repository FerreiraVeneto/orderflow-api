from collections.abc import Callable
from decimal import Decimal
from itertools import count

import pytest
from django.conf import settings
from django.db import connection

from catalog.models import Category, Product
from inventory.models import Inventory

ProductFactory = Callable[[int], tuple[Product, Inventory]]


@pytest.fixture(autouse=True)
def require_real_postgresql() -> None:
    if connection.vendor == "postgresql":
        return
    if settings.SETTINGS_MODULE == "config.integration_test_settings":
        pytest.fail("integration settings must use a real PostgreSQL database")
    pytest.skip("requires a real PostgreSQL database")


@pytest.fixture
def integration_category(db) -> Category:
    return Category.objects.create(
        name="PostgreSQL integration",
        slug="postgresql-integration",
    )


@pytest.fixture
def product_factory(integration_category: Category) -> ProductFactory:
    sequence = count(1)

    def create_product(quantity: int = 10) -> tuple[Product, Inventory]:
        number = next(sequence)
        product = Product.objects.create(
            category=integration_category,
            name=f"Integration product {number}",
            slug=f"integration-product-{number}",
            sku=f"PG-{number:03d}",
            price=Decimal("25.00"),
        )
        inventory = Inventory.objects.create(product=product, quantity=quantity)
        return product, inventory

    return create_product
