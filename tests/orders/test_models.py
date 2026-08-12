from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from catalog.models import Product
from orders.models import Order, OrderItem


@pytest.mark.django_db
def test_order_and_item_preserve_decimal_price_snapshot(
    order_product: Product,
) -> None:
    order = Order.objects.create(total_amount=Decimal("399.80"))
    item = OrderItem.objects.create(
        order=order,
        product=order_product,
        quantity=2,
        unit_price=Decimal("199.90"),
    )

    assert order.status == Order.Status.CONFIRMED
    assert order.total_amount == Decimal("399.80")
    assert item.unit_price == Decimal("199.90")


@pytest.mark.django_db
def test_database_rejects_nonpositive_order_item_quantity(
    order_product: Product,
) -> None:
    order = Order.objects.create(total_amount=Decimal("0.00"))

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderItem.objects.create(
            order=order,
            product=order_product,
            quantity=0,
            unit_price=order_product.price,
        )


@pytest.mark.django_db
def test_database_rejects_unsupported_order_status() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Order.objects.create(
            status="pending",
            total_amount=Decimal("0.00"),
        )


@pytest.mark.django_db
def test_order_item_protects_product_and_order_history(
    order_product: Product,
) -> None:
    order = Order.objects.create(total_amount=order_product.price)
    item = OrderItem.objects.create(
        order=order,
        product=order_product,
        quantity=1,
        unit_price=order_product.price,
    )

    with pytest.raises(ProtectedError):
        order_product.delete()
    with pytest.raises(ProtectedError):
        order.delete()

    assert Product.objects.filter(id=order_product.id).exists()
    assert Order.objects.filter(id=order.id).exists()
    assert OrderItem.objects.filter(id=item.id).exists()
