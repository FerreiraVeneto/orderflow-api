from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from rest_framework import status
from rest_framework.test import APIClient

from catalog.models import Product
from inventory.models import Inventory, StockAdjustment
from orders.models import Order, OrderItem
from tests.integration.conftest import ProductFactory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.django_db(transaction=True),
]


def test_postgresql_rejects_negative_inventory(
    product_factory: ProductFactory,
) -> None:
    product, _ = product_factory()

    with pytest.raises(IntegrityError), transaction.atomic():
        Inventory.objects.create(product=product, quantity=-1)


def test_postgresql_rejects_zero_stock_adjustment(
    product_factory: ProductFactory,
) -> None:
    _, inventory = product_factory()

    with pytest.raises(IntegrityError), transaction.atomic():
        StockAdjustment.objects.create(
            inventory=inventory,
            quantity_delta=0,
            reason="invalid",
        )


def test_postgresql_rejects_nonpositive_order_item_quantity(
    product_factory: ProductFactory,
) -> None:
    product, _ = product_factory()
    order = Order.objects.create(total_amount=Decimal("0.00"))

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=0,
            unit_price=product.price,
        )


def test_postgresql_rejects_duplicate_product_in_order(
    product_factory: ProductFactory,
) -> None:
    product, _ = product_factory()
    order = Order.objects.create(total_amount=product.price * 2)
    OrderItem.objects.create(
        order=order,
        product=product,
        quantity=1,
        unit_price=product.price,
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=1,
            unit_price=product.price,
        )


def test_postgresql_rejects_negative_order_total() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Order.objects.create(total_amount=Decimal("-0.01"))


def test_postgresql_rejects_negative_unit_price(
    product_factory: ProductFactory,
) -> None:
    product, _ = product_factory()
    order = Order.objects.create(total_amount=Decimal("0.00"))

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=1,
            unit_price=Decimal("-0.01"),
        )


def test_product_with_inventory_is_protected_by_api(
    product_factory: ProductFactory,
) -> None:
    product, inventory = product_factory()

    response = APIClient().delete(f"/api/products/{product.id}/")

    assert response.status_code == status.HTTP_409_CONFLICT
    assert Product.objects.filter(id=product.id).exists()
    assert Inventory.objects.filter(id=inventory.id).exists()


def test_product_with_order_item_is_protected_by_api(
    product_factory: ProductFactory,
) -> None:
    product, inventory = product_factory()
    inventory.delete()
    order = Order.objects.create(total_amount=product.price)
    item = OrderItem.objects.create(
        order=order,
        product=product,
        quantity=1,
        unit_price=product.price,
    )

    response = APIClient().delete(f"/api/products/{product.id}/")

    assert response.status_code == status.HTTP_409_CONFLICT
    assert Product.objects.filter(id=product.id).exists()
    assert OrderItem.objects.filter(id=item.id).exists()


def test_inventory_with_adjustment_is_protected(
    product_factory: ProductFactory,
) -> None:
    _, inventory = product_factory()
    adjustment = StockAdjustment.objects.create(
        inventory=inventory,
        quantity_delta=1,
        reason="received",
    )

    with pytest.raises(ProtectedError):
        inventory.delete()

    assert Inventory.objects.filter(id=inventory.id).exists()
    assert StockAdjustment.objects.filter(id=adjustment.id).exists()


def test_postgresql_foreign_keys_prevent_orphaned_history(
    product_factory: ProductFactory,
) -> None:
    inventory_product, inventory = product_factory()
    StockAdjustment.objects.create(
        inventory=inventory,
        quantity_delta=1,
        reason="received",
    )
    order_product, order_inventory = product_factory()
    order_inventory.delete()
    order = Order.objects.create(total_amount=order_product.price)
    OrderItem.objects.create(
        order=order,
        product=order_product,
        quantity=1,
        unit_price=order_product.price,
    )

    statements = [
        ("DELETE FROM catalog_product WHERE id = %s", [inventory_product.id]),
        ("DELETE FROM catalog_product WHERE id = %s", [order_product.id]),
        ("DELETE FROM inventory_inventory WHERE id = %s", [inventory.id]),
    ]
    for statement, parameters in statements:
        with pytest.raises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(statement, parameters)

    assert Product.objects.filter(id=inventory_product.id).exists()
    assert Product.objects.filter(id=order_product.id).exists()
    assert Inventory.objects.filter(id=inventory.id).exists()
