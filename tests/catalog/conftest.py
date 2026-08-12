from decimal import Decimal

import pytest

from catalog.models import Category, Product


@pytest.fixture
def category(db) -> Category:
    return Category.objects.create(
        name="Electronics",
        slug="electronics",
    )


@pytest.fixture
def product(db, category: Category) -> Product:
    return Product.objects.create(
        category=category,
        name="Mechanical Keyboard",
        slug="mechanical-keyboard",
        sku="KEYBOARD-001",
        description="A compact mechanical keyboard.",
        price=Decimal("399.90"),
    )
