from decimal import Decimal

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from catalog.models import Category, Product


@pytest.mark.django_db
def test_category_list(api_client: APIClient, category: Category) -> None:
    response = api_client.get("/api/categories/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()[0]["id"] == category.id


@pytest.mark.django_db
def test_category_detail(api_client: APIClient, category: Category) -> None:
    response = api_client.get(f"/api/categories/{category.id}/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == category.slug


@pytest.mark.django_db
def test_category_creation(api_client: APIClient) -> None:
    response = api_client.post(
        "/api/categories/",
        {"name": "Books", "slug": "books"},
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert Category.objects.filter(slug="books").exists()


@pytest.mark.django_db
def test_category_whitespace_fields_return_bad_request(api_client: APIClient) -> None:
    response = api_client.post(
        "/api/categories/",
        {"name": "   ", "slug": "   "},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert {"name", "slug"} <= response.json().keys()


@pytest.mark.django_db
def test_duplicate_category_slug_returns_bad_request(
    api_client: APIClient,
    category: Category,
) -> None:
    response = api_client.post(
        "/api/categories/",
        {"name": "Duplicate", "slug": category.slug},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "slug" in response.json()


@pytest.mark.django_db
def test_category_partial_update(api_client: APIClient, category: Category) -> None:
    response = api_client.patch(
        f"/api/categories/{category.id}/",
        {"name": "Consumer Electronics"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    category.refresh_from_db()
    assert category.name == "Consumer Electronics"
    assert category.slug == "electronics"
    assert category.is_active is True


@pytest.mark.django_db
def test_category_deletion(api_client: APIClient, category: Category) -> None:
    response = api_client.delete(f"/api/categories/{category.id}/")

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert Category.objects.filter(id=category.id).exists() is False


@pytest.mark.django_db
def test_category_deletion_with_products_is_blocked(
    api_client: APIClient,
    category: Category,
    product: Product,
) -> None:
    response = api_client.delete(f"/api/categories/{category.id}/")

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {
        "detail": "Category cannot be deleted while it has products."
    }
    assert Category.objects.filter(id=category.id).exists()
    assert Product.objects.filter(id=product.id, category=category).exists()


@pytest.mark.django_db
def test_product_list(api_client: APIClient, product: Product) -> None:
    response = api_client.get("/api/products/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()[0]["id"] == product.id


@pytest.mark.django_db
def test_product_detail(api_client: APIClient, product: Product) -> None:
    response = api_client.get(f"/api/products/{product.id}/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["sku"] == product.sku


@pytest.mark.django_db
def test_product_creation(api_client: APIClient, category: Category) -> None:
    response = api_client.post(
        "/api/products/",
        {
            "category": category.id,
            "name": "USB-C Hub",
            "slug": "usb-c-hub",
            "sku": "HUB-001",
            "description": "Seven-port USB-C hub.",
            "price": "249.90",
        },
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    product = Product.objects.get(sku="HUB-001")
    assert product.price == Decimal("249.90")


@pytest.mark.django_db
def test_product_whitespace_fields_return_bad_request(
    api_client: APIClient,
    category: Category,
) -> None:
    response = api_client.post(
        "/api/products/",
        {
            "category": category.id,
            "name": "   ",
            "slug": "   ",
            "sku": "   ",
            "price": "10.00",
        },
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert {"name", "slug", "sku"} <= response.json().keys()


@pytest.mark.django_db
def test_duplicate_product_sku_returns_bad_request(
    api_client: APIClient,
    category: Category,
    product: Product,
) -> None:
    response = api_client.post(
        "/api/products/",
        {
            "category": category.id,
            "name": "Duplicate SKU",
            "slug": "duplicate-sku",
            "sku": product.sku,
            "price": "10.00",
        },
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "sku" in response.json()


@pytest.mark.django_db
def test_negative_product_price_returns_bad_request(
    api_client: APIClient,
    category: Category,
) -> None:
    response = api_client.post(
        "/api/products/",
        {
            "category": category.id,
            "name": "Invalid product",
            "slug": "invalid-api-product",
            "sku": "INVALID-API-001",
            "price": "-0.01",
        },
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "price" in response.json()


@pytest.mark.django_db
def test_product_update(
    api_client: APIClient,
    category: Category,
    product: Product,
) -> None:
    response = api_client.put(
        f"/api/products/{product.id}/",
        {
            "category": category.id,
            "name": "Mechanical Keyboard Pro",
            "slug": product.slug,
            "sku": product.sku,
            "description": product.description,
            "price": "449.90",
            "is_active": True,
        },
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    product.refresh_from_db()
    assert product.name == "Mechanical Keyboard Pro"
    assert product.price == Decimal("449.90")


@pytest.mark.django_db
def test_product_deletion(api_client: APIClient, product: Product) -> None:
    response = api_client.delete(f"/api/products/{product.id}/")

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert Product.objects.filter(id=product.id).exists() is False
