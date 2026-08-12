from rest_framework import status
from rest_framework.test import APIClient


def test_openapi_schema_can_be_generated(api_client: APIClient) -> None:
    response = api_client.get(
        "/api/schema/",
        headers={"accept": "application/vnd.oai.openapi+json"},
    )

    assert response.status_code == status.HTTP_200_OK
    schema = response.json()
    assert schema["info"]["title"] == "OrderFlow API"
    paths = schema["paths"]
    assert "/api/health/" in paths
    assert "/api/categories/" in paths
    assert "/api/categories/{id}/" in paths
    assert "/api/products/" in paths
    assert "/api/products/{id}/" in paths
    assert {"get", "post"} <= paths["/api/categories/"].keys()
    assert {"get", "put", "patch", "delete"} <= paths["/api/categories/{id}/"].keys()
    assert "409" in paths["/api/categories/{id}/"]["delete"]["responses"]
    assert {"get", "post"} <= paths["/api/products/"].keys()
    assert {"get", "put", "patch", "delete"} <= paths["/api/products/{id}/"].keys()
    assert "409" in paths["/api/products/{id}/"]["delete"]["responses"]
    assert "get" in paths["/api/products/{product_id}/inventory/"]
    assert "post" in paths["/api/products/{product_id}/inventory/adjust/"]
    assert set(paths["/api/orders/"]) == {"get", "post"}
    assert set(paths["/api/orders/{order_id}/"]) == {"get"}
