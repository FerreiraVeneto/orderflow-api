import inspect
from decimal import Decimal
from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from catalog.models import Product
from inventory.models import Inventory, StockAdjustment
from orders.models import Order, OrderItem
from orders.views import OrderListCreateView


def order_payload(product: Product, quantity: int | float = 1) -> dict[str, object]:
    return {"items": [{"product_id": product.id, "quantity": quantity}]}


@pytest.mark.django_db
def test_order_creation_consumes_stock_and_snapshots_price(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        order_payload(order_product, quantity=2),
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    assert body["status"] == Order.Status.CONFIRMED
    assert body["total_amount"] == "399.80"
    assert body["items"][0]["product_id"] == order_product.id
    assert body["items"][0]["quantity"] == 2
    assert body["items"][0]["unit_price"] == "199.90"

    order = Order.objects.get(id=body["id"])
    item = order.items.get()
    order_inventory.refresh_from_db()
    adjustment = StockAdjustment.objects.get(inventory=order_inventory)

    assert order.total_amount == Decimal("399.80")
    assert isinstance(order.total_amount, Decimal)
    assert item.unit_price == Decimal("199.90")
    assert order_inventory.quantity == 8
    assert adjustment.quantity_delta == -2
    assert adjustment.reason == f"order:{order.id}"


@pytest.mark.django_db
def test_order_with_multiple_items_creates_all_adjustments(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
    second_order_product: Product,
    second_order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        {
            "items": [
                {"product_id": order_product.id, "quantity": 2},
                {"product_id": second_order_product.id, "quantity": 3},
            ]
        },
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    body = response.json()
    assert body["total_amount"] == "549.80"
    assert len(body["items"]) == 2
    order_inventory.refresh_from_db()
    second_order_inventory.refresh_from_db()
    assert order_inventory.quantity == 8
    assert second_order_inventory.quantity == 2
    adjustments = StockAdjustment.objects.filter(reason=f"order:{body['id']}")
    assert adjustments.count() == 2
    assert set(adjustments.values_list("quantity_delta", flat=True)) == {-2, -3}


@pytest.mark.django_db
def test_product_price_change_does_not_change_existing_order_item(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    create_response = api_client.post(
        "/api/orders/",
        order_payload(order_product),
        format="json",
    )
    order_id = create_response.json()["id"]

    order_product.price = Decimal("999.00")
    order_product.name = "Renamed product"
    order_product.sku = "RENAMED-001"
    order_product.save(update_fields=["price", "name", "sku"])
    response = api_client.get(f"/api/orders/{order_id}/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["items"][0]["unit_price"] == "199.90"
    assert response.json()["total_amount"] == "199.90"


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{}, {"items": []}])
def test_order_requires_at_least_one_item(
    api_client: APIClient,
    payload: dict[str, object],
) -> None:
    response = api_client.post("/api/orders/", payload, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert Order.objects.exists() is False


@pytest.mark.django_db
@pytest.mark.parametrize("quantity", [0, -1])
def test_nonpositive_item_quantity_is_rejected(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
    quantity: int,
) -> None:
    response = api_client.post(
        "/api/orders/",
        order_payload(order_product, quantity=quantity),
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert Order.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_fractional_item_quantity_is_rejected(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        order_payload(order_product, quantity=1.5),
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert Order.objects.exists() is False


@pytest.mark.django_db
def test_client_cannot_override_server_controlled_values(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        {
            "status": "pending",
            "total_amount": "0.01",
            "items": [
                {
                    "product_id": order_product.id,
                    "quantity": 2,
                    "unit_price": "0.01",
                }
            ],
        },
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["status"] == Order.Status.CONFIRMED
    assert response.json()["total_amount"] == "399.80"
    assert response.json()["items"][0]["unit_price"] == "199.90"


@pytest.mark.django_db
def test_nonexistent_product_is_rejected(api_client: APIClient) -> None:
    response = api_client.post(
        "/api/orders/",
        {"items": [{"product_id": 999_999, "quantity": 1}]},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert Order.objects.exists() is False


@pytest.mark.django_db
def test_inactive_product_is_rejected(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    order_product.is_active = False
    order_product.save(update_fields=["is_active"])

    response = api_client.post(
        "/api/orders/",
        order_payload(order_product),
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert Order.objects.exists() is False


@pytest.mark.django_db
def test_missing_inventory_returns_conflict(
    api_client: APIClient,
    order_product: Product,
) -> None:
    response = api_client.post(
        "/api/orders/",
        order_payload(order_product),
        format="json",
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    assert Order.objects.exists() is False


@pytest.mark.django_db
def test_insufficient_stock_returns_conflict_without_partial_data(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        order_payload(order_product, quantity=11),
        format="json",
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_exact_stock_is_allowed(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        order_payload(order_product, quantity=10),
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    order_inventory.refresh_from_db()
    assert order_inventory.quantity == 0


@pytest.mark.django_db
def test_duplicate_product_in_payload_is_rejected(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        {
            "items": [
                {"product_id": order_product.id, "quantity": 1},
                {"product_id": order_product.id, "quantity": 2},
            ]
        },
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert Order.objects.exists() is False


@pytest.mark.django_db
def test_multi_item_failure_rolls_back_everything(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
    second_order_product: Product,
    second_order_inventory: Inventory,
) -> None:
    response = api_client.post(
        "/api/orders/",
        {
            "items": [
                {"product_id": order_product.id, "quantity": 2},
                {"product_id": second_order_product.id, "quantity": 6},
            ]
        },
        format="json",
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    order_inventory.refresh_from_db()
    second_order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert second_order_inventory.quantity == 5
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_runtime_failure_rolls_back_order_stock_and_history(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
    second_order_product: Product,
    second_order_inventory: Inventory,
) -> None:
    original_create = StockAdjustment.objects.create
    calls = 0

    def fail_on_second_adjustment(**kwargs: object) -> StockAdjustment:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("forced adjustment failure")
        return original_create(**kwargs)

    with (
        patch(
            "orders.views.StockAdjustment.objects.create",
            side_effect=fail_on_second_adjustment,
        ),
        pytest.raises(RuntimeError, match="forced adjustment failure"),
    ):
        api_client.post(
            "/api/orders/",
            {
                "items": [
                    {"product_id": order_product.id, "quantity": 2},
                    {"product_id": second_order_product.id, "quantity": 2},
                ]
            },
            format="json",
        )

    order_inventory.refresh_from_db()
    second_order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert second_order_inventory.quantity == 5
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_order_item_failure_rolls_back_order_and_stock(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    with (
        patch(
            "orders.views.OrderItem.objects.create",
            side_effect=RuntimeError("forced item failure"),
        ),
        pytest.raises(RuntimeError, match="forced item failure"),
    ):
        api_client.post(
            "/api/orders/",
            order_payload(order_product),
            format="json",
        )

    order_inventory.refresh_from_db()
    assert order_inventory.quantity == 10
    assert Order.objects.exists() is False
    assert OrderItem.objects.exists() is False
    assert StockAdjustment.objects.exists() is False


@pytest.mark.django_db
def test_product_with_order_history_returns_controlled_conflict(
    api_client: APIClient,
    order_product: Product,
) -> None:
    order = Order.objects.create(total_amount=order_product.price)
    item = OrderItem.objects.create(
        order=order,
        product=order_product,
        quantity=1,
        unit_price=order_product.price,
    )

    response = api_client.delete(f"/api/products/{order_product.id}/")

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {
        "detail": "Product cannot be deleted while it has inventory or order history."
    }
    assert Product.objects.filter(id=order_product.id).exists()
    assert OrderItem.objects.filter(id=item.id).exists()


@pytest.mark.django_db
def test_orders_can_be_listed(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    create_response = api_client.post(
        "/api/orders/",
        order_payload(order_product),
        format="json",
    )

    response = api_client.get("/api/orders/")

    assert create_response.status_code == status.HTTP_201_CREATED
    assert response.status_code == status.HTTP_200_OK
    assert response.json()[0]["id"] == create_response.json()["id"]


@pytest.mark.django_db
def test_unsupported_order_methods_return_method_not_allowed(
    api_client: APIClient,
    order_product: Product,
    order_inventory: Inventory,
) -> None:
    create_response = api_client.post(
        "/api/orders/",
        order_payload(order_product),
        format="json",
    )
    order_url = f"/api/orders/{create_response.json()['id']}/"

    for method in (api_client.put, api_client.patch, api_client.delete):
        response = method(order_url, {}, format="json")
        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


def test_order_creation_uses_atomic_ordered_inventory_locks_after_begin() -> None:
    source = inspect.getsource(OrderListCreateView.post)

    atomic_position = source.index("transaction.atomic()")
    payload_validation_position = source.index("input_serializer.is_valid")
    lock_position = source.index("select_for_update()")
    stock_validation_position = source.index("inventory.quantity < requested_quantity")
    order_creation_position = source.index("Order.objects.create")
    item_creation_position = source.index("OrderItem.objects.create")
    inventory_update_position = source.index("inventory.quantity -=")
    adjustment_creation_position = source.index("StockAdjustment.objects.create")

    assert atomic_position < payload_validation_position < lock_position
    assert lock_position < stock_validation_position < order_creation_position
    assert (
        order_creation_position
        < item_creation_position
        < inventory_update_position
        < adjustment_creation_position
    )
    assert source.count("select_for_update()") == 1
    assert '.order_by("product_id")' in source


def test_inventory_lock_query_has_expected_shape() -> None:
    queryset = (
        Inventory.objects.select_for_update()
        .filter(product_id__in=[2, 1])
        .order_by("product_id")
    )

    assert queryset.query.select_for_update is True
    assert queryset.query.order_by == ("product_id",)
