from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response


@extend_schema(
    responses={
        status.HTTP_200_OK: inline_serializer(
            name="HealthResponse",
            fields={"status": serializers.CharField()},
        )
    }
)
@api_view(["GET"])
def health_check(request: Request) -> Response:
    """Report that the API process is available."""
    return Response({"status": "ok"}, status=status.HTTP_200_OK)
