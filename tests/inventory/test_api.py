import inspect
from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from catalog.models import Product
from inventory.models import Inventory, StockAdjustment
from inventory.views import StockAdjustmentView


@pytest.mark.django_db
def test_inventory_can_be_retrieved(
    api_client: APIClient,
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    response = api_client.get(f"/api/products/{inventory_product.id}/inventory/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["product"] == inventory_product.id
    assert response.json()["quantity"] == inventory.quantity


@pytest.mark.django_db
def test_inventory_is_created_by_first_positive_adjustment(
    api_client: APIClient,
    inventory_product: Product,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": 10, "reason": "initial stock"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["product"] == inventory_product.id
    assert response.json()["quantity"] == 10
    assert response.json()["adjustment"]["quantity_delta"] == 10
    inventory = Inventory.objects.get(product=inventory_product)
    assert inventory.quantity == 10
    assert inventory.adjustments.count() == 1


@pytest.mark.django_db
def test_negative_adjustment_reduces_inventory(
    api_client: APIClient,
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": -3, "reason": "damaged item"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    inventory.refresh_from_db()
    assert inventory.quantity == 7
    adjustment = StockAdjustment.objects.get(inventory=inventory)
    assert adjustment.quantity_delta == -3
    assert adjustment.reason == "damaged item"


@pytest.mark.django_db
def test_positive_adjustment_increases_existing_inventory(
    api_client: APIClient,
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": 4, "reason": "supplier delivery"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    inventory.refresh_from_db()
    assert inventory.quantity == 14
    assert response.json()["quantity"] == inventory.quantity
    assert response.json()["adjustment"]["quantity_delta"] == 4
    assert StockAdjustment.objects.get(inventory=inventory).quantity_delta == 4


@pytest.mark.django_db
def test_zero_adjustment_is_rejected_without_record(
    api_client: APIClient,
    inventory_product: Product,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": 0, "reason": "no change"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert Inventory.objects.filter(product=inventory_product).exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_adjustment_cannot_reduce_inventory_below_zero(
    api_client: APIClient,
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": -11, "reason": "shipment"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    inventory.refresh_from_db()
    assert inventory.quantity == 10
    assert StockAdjustment.objects.filter(inventory=inventory).exists() is False


@pytest.mark.django_db
def test_negative_first_adjustment_creates_no_partial_inventory(
    api_client: APIClient,
    inventory_product: Product,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": -1, "reason": "invalid initial shipment"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert Inventory.objects.filter(product=inventory_product).exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_whitespace_reason_is_rejected_without_record(
    api_client: APIClient,
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    response = api_client.post(
        f"/api/products/{inventory_product.id}/inventory/adjust/",
        {"quantity_delta": 1, "reason": "   "},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    inventory.refresh_from_db()
    assert inventory.quantity == 10
    assert StockAdjustment.objects.filter(inventory=inventory).exists() is False


@pytest.mark.django_db
def test_first_adjustment_rolls_back_if_history_creation_fails(
    api_client: APIClient,
    inventory_product: Product,
) -> None:
    with (
        patch(
            "inventory.views.StockAdjustment.objects.create",
            side_effect=RuntimeError("forced history failure"),
        ),
        pytest.raises(RuntimeError, match="forced history failure"),
    ):
        api_client.post(
            f"/api/products/{inventory_product.id}/inventory/adjust/",
            {"quantity_delta": 5, "reason": "supplier delivery"},
            format="json",
        )

    assert Inventory.objects.filter(product=inventory_product).exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_product_with_inventory_history_cannot_be_deleted(
    api_client: APIClient,
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    adjustment = StockAdjustment.objects.create(
        inventory=inventory,
        quantity_delta=10,
        reason="Initial stock",
    )

    response = api_client.delete(f"/api/products/{inventory_product.id}/")

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {
        "detail": "Product cannot be deleted while it has inventory or order history."
    }
    assert Product.objects.filter(id=inventory_product.id).exists()
    assert Inventory.objects.filter(id=inventory.id).exists()
    assert StockAdjustment.objects.filter(id=adjustment.id).exists()


@pytest.mark.django_db
def test_nonexistent_product_adjustment_returns_not_found(
    api_client: APIClient,
) -> None:
    response = api_client.post(
        "/api/products/999999/inventory/adjust/",
        {"quantity_delta": 1, "reason": "initial stock"},
        format="json",
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert Inventory.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_missing_inventory_returns_not_found(
    api_client: APIClient,
    inventory_product: Product,
) -> None:
    response = api_client.get(f"/api/products/{inventory_product.id}/inventory/")

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_adjustment_locks_inventory_before_calculating_quantity() -> None:
    source = inspect.getsource(StockAdjustmentView.post)

    atomic_position = source.index("transaction.atomic()")
    lock_position = source.index("select_for_update()")
    quantity_calculation_position = source.index("updated_quantity =")

    assert atomic_position < lock_position < quantity_calculation_position
    assert source.count("select_for_update()") == 1
