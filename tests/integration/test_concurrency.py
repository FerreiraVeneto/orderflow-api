import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

import pytest
from django.db import IntegrityError, connection, transaction
from rest_framework import status
from rest_framework.test import APIClient

from catalog.models import Category, Product
from inventory.models import Inventory, StockAdjustment
from orders.models import Order, OrderItem
from tests.integration.conftest import ProductFactory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.django_db(transaction=True),
]

RequestSpec = tuple[str, dict[str, object]]
ResponseData = tuple[int, dict[str, object]]


def post_concurrently(requests: Iterable[RequestSpec]) -> list[ResponseData]:
    request_list = list(requests)
    start = Barrier(len(request_list) + 1)
    backend_pids: list[int] = []

    def send(request_spec: RequestSpec) -> ResponseData:
        url, payload = request_spec
        connection.close()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                backend_pids.append(cursor.fetchone()[0])
            client = APIClient()
            start.wait(timeout=5)
            response = client.post(url, payload, format="json")
            return response.status_code, response.json()
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=len(request_list)) as executor:
        futures = [executor.submit(send, request) for request in request_list]
        start.wait(timeout=5)
        responses = [future.result(timeout=15) for future in futures]

    assert len(set(backend_pids)) == len(request_list)
    return responses


def order_request(product_id: int, quantity: int) -> RequestSpec:
    return (
        "/api/orders/",
        {"items": [{"product_id": product_id, "quantity": quantity}]},
    )


def test_concurrent_orders_prevent_overselling(
    product_factory: ProductFactory,
) -> None:
    product, inventory = product_factory(5)

    responses = post_concurrently(
        [order_request(product.id, 4), order_request(product.id, 4)]
    )

    assert sorted(code for code, _ in responses) == [
        status.HTTP_201_CREATED,
        status.HTTP_409_CONFLICT,
    ]
    conflict_body = next(
        body for code, body in responses if code == status.HTTP_409_CONFLICT
    )
    assert conflict_body == {"detail": f"Insufficient stock for product {product.id}."}
    inventory.refresh_from_db()
    assert inventory.quantity == 1
    assert Order.objects.count() == 1
    order = Order.objects.get(status=Order.Status.CONFIRMED)
    assert (
        OrderItem.objects.filter(
            order=order,
            product=product,
            quantity=4,
        ).count()
        == 1
    )
    adjustment = StockAdjustment.objects.get(
        inventory=inventory,
        quantity_delta=-4,
    )
    assert adjustment.reason == f"order:{order.id}"


def test_waiting_transaction_observes_quantity_after_lock_release(
    product_factory: ProductFactory,
) -> None:
    _, inventory = product_factory(10)
    holder_locked = Event()
    release_holder = Event()
    waiter_acquired = Event()
    waiter_pid: list[int] = []
    observed_quantities: list[int] = []

    def hold_inventory_lock() -> None:
        connection.close()
        try:
            with transaction.atomic():
                locked = Inventory.objects.select_for_update().get(id=inventory.id)
                holder_locked.set()
                if not release_holder.wait(timeout=10):
                    raise TimeoutError("holder was not released")
                locked.quantity = 6
                locked.save(update_fields=["quantity", "updated_at"])
        finally:
            connection.close()

    def wait_for_inventory_lock() -> None:
        if not holder_locked.wait(timeout=5):
            raise TimeoutError("holder did not acquire the lock")
        connection.close()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                waiter_pid.append(cursor.fetchone()[0])
            with transaction.atomic():
                locked = Inventory.objects.select_for_update().get(id=inventory.id)
                waiter_acquired.set()
                observed_quantities.append(locked.quantity)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        holder = executor.submit(hold_inventory_lock)
        assert holder_locked.wait(timeout=5)
        waiter = executor.submit(wait_for_inventory_lock)

        deadline = time.monotonic() + 5
        wait_event_type = None
        try:
            while time.monotonic() < deadline:
                if waiter_pid:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "SELECT wait_event_type FROM pg_stat_activity "
                            "WHERE pid = %s",
                            [waiter_pid[0]],
                        )
                        row = cursor.fetchone()
                    wait_event_type = row[0] if row else None
                    if wait_event_type == "Lock":
                        break
                time.sleep(0.02)

            assert wait_event_type == "Lock"
            assert waiter_acquired.is_set() is False
        finally:
            release_holder.set()

        holder.result(timeout=10)
        waiter.result(timeout=10)

    assert waiter_acquired.is_set()
    assert observed_quantities == [6]


def test_concurrent_orders_with_sufficient_stock_do_not_lose_updates(
    product_factory: ProductFactory,
) -> None:
    product, inventory = product_factory(10)

    responses = post_concurrently(
        [order_request(product.id, 4), order_request(product.id, 4)]
    )

    assert [code for code, _ in responses].count(status.HTTP_201_CREATED) == 2
    inventory.refresh_from_db()
    assert inventory.quantity == 2
    assert Order.objects.count() == 2
    assert (
        StockAdjustment.objects.filter(
            inventory=inventory,
            quantity_delta=-4,
        ).count()
        == 2
    )


def test_inverse_product_payloads_complete_without_deadlock(
    product_factory: ProductFactory,
) -> None:
    first_product, first_inventory = product_factory(10)
    second_product, second_inventory = product_factory(10)
    first_payload = {
        "items": [
            {"product_id": first_product.id, "quantity": 2},
            {"product_id": second_product.id, "quantity": 2},
        ]
    }
    inverse_payload = {
        "items": [
            {"product_id": second_product.id, "quantity": 3},
            {"product_id": first_product.id, "quantity": 3},
        ]
    }

    responses = post_concurrently(
        [("/api/orders/", first_payload), ("/api/orders/", inverse_payload)]
    )

    assert [code for code, _ in responses].count(status.HTTP_201_CREATED) == 2
    first_inventory.refresh_from_db()
    second_inventory.refresh_from_db()
    assert first_inventory.quantity == 5
    assert second_inventory.quantity == 5
    assert Order.objects.count() == 2
    assert OrderItem.objects.count() == 4
    assert StockAdjustment.objects.count() == 4


def test_order_and_inventory_adjustment_share_inventory_lock(
    product_factory: ProductFactory,
) -> None:
    product, inventory = product_factory(10)
    adjustment_request = (
        f"/api/products/{product.id}/inventory/adjust/",
        {"quantity_delta": 5, "reason": "concurrent delivery"},
    )
    worker_pids: list[int] = []

    def send(request_spec: RequestSpec) -> ResponseData:
        connection.close()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                worker_pids.append(cursor.fetchone()[0])
            url, payload = request_spec
            response = APIClient().post(url, payload, format="json")
            return response.status_code, response.json()
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        with transaction.atomic():
            Inventory.objects.select_for_update().get(id=inventory.id)
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                holder_pid = cursor.fetchone()[0]
            futures = [
                executor.submit(send, order_request(product.id, 4)),
                executor.submit(send, adjustment_request),
            ]

            deadline = time.monotonic() + 5
            lock_activity: list[tuple[int, str | None, str | None, list[int]]] = []
            while time.monotonic() < deadline:
                if len(worker_pids) == 2:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "SELECT pid, wait_event_type, wait_event, "
                            "pg_blocking_pids(pid) "
                            "FROM pg_stat_activity WHERE pid IN (%s, %s)",
                            worker_pids,
                        )
                        lock_activity = cursor.fetchall()
                waiting_workers = [
                    pid
                    for pid, wait_type, _, blockers in lock_activity
                    if wait_type == "Lock" and blockers
                ]
                if len(waiting_workers) == 2:
                    break
                time.sleep(0.02)

            assert sorted(waiting_workers) == sorted(worker_pids), lock_activity
            all_blockers = {
                blocker for _, _, _, blockers in lock_activity for blocker in blockers
            }
            assert holder_pid in all_blockers
            assert len(set(worker_pids)) == 2

        responses = [future.result(timeout=15) for future in futures]

    assert sorted(code for code, _ in responses) == [
        status.HTTP_200_OK,
        status.HTTP_201_CREATED,
    ]
    inventory.refresh_from_db()
    assert inventory.quantity == 11
    assert Order.objects.count() == 1
    assert sorted(
        StockAdjustment.objects.filter(inventory=inventory).values_list(
            "quantity_delta", flat=True
        )
    ) == [-4, 5]


def test_concurrent_first_adjustments_rely_on_one_to_one_constraint(
    integration_category: Category,
) -> None:
    product = Product.objects.create(
        category=integration_category,
        name="Concurrent first inventory",
        slug="concurrent-first-inventory",
        sku="PG-FIRST",
        price="25.00",
    )
    create_barrier = Barrier(2)
    original_create = Inventory.objects.create
    backend_pids: list[int] = []

    def racing_create(**kwargs: object) -> Inventory:
        create_barrier.wait(timeout=5)
        return original_create(**kwargs)

    def send_adjustment() -> ResponseData:
        connection.close()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                backend_pids.append(cursor.fetchone()[0])
            response = APIClient().post(
                f"/api/products/{product.id}/inventory/adjust/",
                {"quantity_delta": 5, "reason": "concurrent initial stock"},
                format="json",
            )
            return response.status_code, response.json()
        finally:
            connection.close()

    successes: list[ResponseData] = []
    integrity_errors = 0
    with (
        patch(
            "inventory.views.Inventory.objects.create",
            side_effect=racing_create,
        ),
        ThreadPoolExecutor(max_workers=2) as executor,
    ):
        futures = [executor.submit(send_adjustment) for _ in range(2)]
        for future in futures:
            try:
                successes.append(future.result(timeout=15))
            except IntegrityError:
                integrity_errors += 1

    assert len(set(backend_pids)) == 2
    assert len(successes) == 1
    assert successes[0][0] == status.HTTP_200_OK
    assert successes[0][1]["quantity"] == 5
    assert integrity_errors == 1
    inventory = Inventory.objects.get(product=product)
    assert inventory.quantity == 5
    adjustment = StockAdjustment.objects.get(inventory=inventory)
    assert adjustment.quantity_delta == 5
    assert adjustment.reason == "concurrent initial stock"
