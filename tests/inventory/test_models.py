import pytest
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError

from catalog.models import Product
from inventory.models import Inventory, StockAdjustment


@pytest.mark.django_db
def test_inventory_can_be_created_with_valid_initial_quantity(
    inventory_product: Product,
) -> None:
    inventory = Inventory.objects.create(product=inventory_product, quantity=5)

    assert inventory.product == inventory_product
    assert inventory.quantity == 5
    assert inventory.created_at is not None
    assert inventory.updated_at is not None


@pytest.mark.django_db
def test_product_can_have_only_one_inventory(
    inventory_product: Product,
    inventory: Inventory,
) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Inventory.objects.create(product=inventory_product, quantity=1)


@pytest.mark.django_db
def test_database_rejects_negative_inventory_quantity(
    inventory_product: Product,
) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Inventory.objects.create(product=inventory_product, quantity=-1)


@pytest.mark.django_db
def test_database_rejects_zero_stock_adjustment(inventory: Inventory) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        StockAdjustment.objects.create(
            inventory=inventory,
            quantity_delta=0,
            reason="Invalid adjustment",
        )


@pytest.mark.django_db
def test_inventory_with_adjustments_cannot_be_deleted(inventory: Inventory) -> None:
    adjustment = StockAdjustment.objects.create(
        inventory=inventory,
        quantity_delta=1,
        reason="Received item",
    )

    with pytest.raises(ProtectedError):
        inventory.delete()

    assert Inventory.objects.filter(id=inventory.id).exists()
    assert StockAdjustment.objects.filter(id=adjustment.id).exists()
