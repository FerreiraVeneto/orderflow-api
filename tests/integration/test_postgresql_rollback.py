from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from inventory.models import StockAdjustment
from orders.models import Order, OrderItem
from tests.integration.conftest import ProductFactory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.django_db(transaction=True),
]


def test_second_item_without_stock_rolls_back_in_postgresql(
    product_factory: ProductFactory,
) -> None:
    first_product, first_inventory = product_factory(10)
    second_product, second_inventory = product_factory(1)

    response = APIClient().post(
        "/api/orders/",
        {
            "items": [
                {"product_id": first_product.id, "quantity": 4},
                {"product_id": second_product.id, "quantity": 2},
            ]
        },
        format="json",
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    first_inventory.refresh_from_db()
    second_inventory.refresh_from_db()
    assert (first_inventory.quantity, second_inventory.quantity) == (10, 1)
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


def test_adjustment_failure_rolls_back_in_postgresql(
    product_factory: ProductFactory,
) -> None:
    first_product, first_inventory = product_factory(10)
    second_product, second_inventory = product_factory(10)
    original_create = StockAdjustment.objects.create
    calls = 0

    def fail_on_second_adjustment(**kwargs: object) -> StockAdjustment:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("forced PostgreSQL adjustment failure")
        return original_create(**kwargs)

    with (
        patch(
            "orders.views.StockAdjustment.objects.create",
            side_effect=fail_on_second_adjustment,
        ),
        pytest.raises(RuntimeError, match="forced PostgreSQL adjustment failure"),
    ):
        APIClient().post(
            "/api/orders/",
            {
                "items": [
                    {"product_id": first_product.id, "quantity": 2},
                    {"product_id": second_product.id, "quantity": 3},
                ]
            },
            format="json",
        )

    first_inventory.refresh_from_db()
    second_inventory.refresh_from_db()
    assert (first_inventory.quantity, second_inventory.quantity) == (10, 10)
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


def test_order_item_failure_rolls_back_in_postgresql(
    product_factory: ProductFactory,
) -> None:
    product, inventory = product_factory(10)

    with (
        patch(
            "orders.views.OrderItem.objects.create",
            side_effect=RuntimeError("forced PostgreSQL item failure"),
        ),
        pytest.raises(RuntimeError, match="forced PostgreSQL item failure"),
    ):
        APIClient().post(
            "/api/orders/",
            {"items": [{"product_id": product.id, "quantity": 2}]},
            format="json",
        )

    inventory.refresh_from_db()
    assert inventory.quantity == 10
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False
