from django.db.models.deletion import ProtectedError
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.request import Request
from rest_framework.response import Response

from catalog.models import Category, Product
from catalog.serializers import CategorySerializer, ProductSerializer


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    @extend_schema(
        responses={
            status.HTTP_204_NO_CONTENT: None,
            status.HTTP_409_CONFLICT: inline_serializer(
                name="CategoryDeleteConflict",
                fields={"detail": serializers.CharField()},
            ),
        }
    )
    def destroy(
        self,
        request: Request,
        *args: object,
        **kwargs: object,
    ) -> Response:
        category = self.get_object()

        try:
            self.perform_destroy(category)
        except ProtectedError:
            return Response(
                {"detail": "Category cannot be deleted while it has products."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.select_related("category")
    serializer_class = ProductSerializer

    @extend_schema(
        responses={
            status.HTTP_204_NO_CONTENT: None,
            status.HTTP_409_CONFLICT: inline_serializer(
                name="ProductDeleteConflict",
                fields={"detail": serializers.CharField()},
            ),
        }
    )
    def destroy(
        self,
        request: Request,
        *args: object,
        **kwargs: object,
    ) -> Response:
        product = self.get_object()

        try:
            self.perform_destroy(product)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "Product cannot be deleted while it has inventory "
                        "or order history."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)
