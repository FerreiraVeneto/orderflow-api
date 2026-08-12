from rest_framework import status
from rest_framework.test import APIClient


def test_health_endpoint_returns_expected_response(api_client: APIClient) -> None:
    response = api_client.get("/api/health/")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok"}
