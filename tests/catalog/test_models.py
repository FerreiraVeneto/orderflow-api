from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from catalog.models import Category, Product
from catalog.serializers import ProductSerializer


@pytest.mark.django_db
def test_category_can_be_created() -> None:
    category = Category.objects.create(name="Books", slug="books")

    assert category.name == "Books"
    assert category.slug == "books"
    assert category.is_active is True
    assert category.created_at is not None
    assert category.updated_at is not None


@pytest.mark.django_db
def test_product_can_be_created_with_decimal_price(category: Category) -> None:
    product = Product.objects.create(
        category=category,
        name="Wireless Mouse",
        slug="wireless-mouse",
        sku="MOUSE-001",
        price=Decimal("199.90"),
    )
    product.refresh_from_db()

    assert product.category == category
    assert product.price == Decimal("199.90")
    assert isinstance(product.price, Decimal)
    assert ProductSerializer(product).data["price"] == "199.90"
    assert product.is_active is True


@pytest.mark.django_db
def test_product_price_zero_is_allowed(category: Category) -> None:
    product = Product.objects.create(
        category=category,
        name="Free sample",
        slug="free-sample",
        sku="SAMPLE-001",
        price=Decimal("0.00"),
    )

    assert product.price == Decimal("0.00")


@pytest.mark.django_db
def test_database_constraint_rejects_negative_price(category: Category) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Product.objects.create(
            category=category,
            name="Invalid product",
            slug="invalid-database-product",
            sku="INVALID-DB-001",
            price=Decimal("-0.01"),
        )


@pytest.mark.django_db
def test_category_updated_at_changes_when_saved(category: Category) -> None:
    previous_updated_at = category.updated_at
    category.name = "Updated electronics"
    category.save()
    category.refresh_from_db()

    assert category.updated_at > previous_updated_at
