from decimal import Decimal

import pytest

from catalog.models import Category, Product
from catalog.serializers import CategorySerializer, ProductSerializer


@pytest.mark.django_db
def test_duplicate_category_slug_is_rejected(category: Category) -> None:
    serializer = CategorySerializer(
        data={"name": "Another category", "slug": category.slug}
    )

    assert serializer.is_valid() is False
    assert "slug" in serializer.errors


def test_empty_category_slug_is_rejected() -> None:
    serializer = CategorySerializer(data={"name": "Books", "slug": ""})

    assert serializer.is_valid() is False
    assert "slug" in serializer.errors


@pytest.mark.django_db
def test_category_name_is_required() -> None:
    serializer = CategorySerializer(data={"slug": "books"})

    assert serializer.is_valid() is False
    assert "name" in serializer.errors


def test_serializer_managed_fields_are_read_only() -> None:
    managed_fields = {"id", "created_at", "updated_at"}

    for serializer in (CategorySerializer(), ProductSerializer()):
        assert all(serializer.fields[field].read_only for field in managed_fields)


@pytest.mark.django_db
def test_duplicate_product_sku_is_rejected(
    category: Category,
    product: Product,
) -> None:
    serializer = ProductSerializer(
        data={
            "category": category.id,
            "name": "Another keyboard",
            "slug": "another-keyboard",
            "sku": product.sku,
            "price": "199.90",
        }
    )

    assert serializer.is_valid() is False
    assert "sku" in serializer.errors


@pytest.mark.django_db
def test_duplicate_product_slug_is_rejected(
    category: Category,
    product: Product,
) -> None:
    serializer = ProductSerializer(
        data={
            "category": category.id,
            "name": "Another keyboard",
            "slug": product.slug,
            "sku": "KEYBOARD-002",
            "price": "199.90",
        }
    )

    assert serializer.is_valid() is False
    assert "slug" in serializer.errors


@pytest.mark.django_db
def test_product_category_and_name_are_required() -> None:
    serializer = ProductSerializer(
        data={
            "slug": "incomplete-product",
            "sku": "INCOMPLETE-001",
            "price": "10.00",
        }
    )

    assert serializer.is_valid() is False
    assert "category" in serializer.errors
    assert "name" in serializer.errors


@pytest.mark.django_db
def test_nonexistent_product_category_is_rejected() -> None:
    serializer = ProductSerializer(
        data={
            "category": 999_999,
            "name": "Orphan product",
            "slug": "orphan-product",
            "sku": "ORPHAN-001",
            "price": "10.00",
        }
    )

    assert serializer.is_valid() is False
    assert "category" in serializer.errors


@pytest.mark.django_db
def test_negative_product_price_is_rejected(category: Category) -> None:
    serializer = ProductSerializer(
        data={
            "category": category.id,
            "name": "Invalid product",
            "slug": "invalid-product",
            "sku": "INVALID-001",
            "price": Decimal("-0.01"),
        }
    )

    assert serializer.is_valid() is False
    assert "price" in serializer.errors
