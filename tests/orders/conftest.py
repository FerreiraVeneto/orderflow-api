from decimal import Decimal

import pytest

from catalog.models import Category, Product
from inventory.models import Inventory


@pytest.fixture
def order_category(db) -> Category:
    return Category.objects.create(name="Order category", slug="order-category")


@pytest.fixture
def order_product(order_category: Category) -> Product:
    return Product.objects.create(
        category=order_category,
        name="Order product",
        slug="order-product",
        sku="ORDER-001",
        price=Decimal("199.90"),
    )


@pytest.fixture
def order_inventory(order_product: Product) -> Inventory:
    return Inventory.objects.create(product=order_product, quantity=10)


@pytest.fixture
def second_order_product(order_category: Category) -> Product:
    return Product.objects.create(
        category=order_category,
        name="Second order product",
        slug="second-order-product",
        sku="ORDER-002",
        price=Decimal("50.00"),
    )


@pytest.fixture
def second_order_inventory(second_order_product: Product) -> Inventory:
    return Inventory.objects.create(product=second_order_product, quantity=5)
