from rest_framework import status
from rest_framework.test import APIClient


def test_openapi_schema_can_be_generated(api_client: APIClient) -> None:
    response = api_client.get(
        "/api/schema/",
        headers={"accept": "application/vnd.oai.openapi+json"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert "/api/health/" in response.json()["paths"]
