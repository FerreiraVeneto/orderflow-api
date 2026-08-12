from decimal import Decimal

import pytest

from catalog.models import Category, Product
from inventory.models import Inventory


@pytest.fixture
def inventory_product(db) -> Product:
    category = Category.objects.create(
        name="Inventory category",
        slug="inventory-category",
    )
    return Product.objects.create(
        category=category,
        name="Inventory product",
        slug="inventory-product",
        sku="INVENTORY-001",
        price=Decimal("199.90"),
    )


@pytest.fixture
def inventory(db, inventory_product: Product) -> Inventory:
    return Inventory.objects.create(product=inventory_product, quantity=10)
