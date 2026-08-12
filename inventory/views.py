from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Product
from inventory.models import Inventory, StockAdjustment
from inventory.serializers import (
    InventoryAdjustmentResponseSerializer,
    InventorySerializer,
    StockAdjustmentInputSerializer,
)


class ProductInventoryView(APIView):
    @extend_schema(
        responses={
            status.HTTP_200_OK: InventorySerializer,
            status.HTTP_404_NOT_FOUND: inline_serializer(
                name="InventoryNotFound",
                fields={"detail": serializers.CharField()},
            ),
        }
    )
    def get(self, request: Request, product_id: int) -> Response:
        inventory = get_object_or_404(
            Inventory.objects.select_related("product"),
            product_id=product_id,
        )
        return Response(InventorySerializer(inventory).data)


class StockAdjustmentView(APIView):
    @extend_schema(
        request=StockAdjustmentInputSerializer,
        responses={
            status.HTTP_200_OK: InventoryAdjustmentResponseSerializer,
            status.HTTP_400_BAD_REQUEST: inline_serializer(
                name="StockAdjustmentInvalid",
                fields={
                    "quantity_delta": serializers.ListField(required=False),
                    "reason": serializers.ListField(required=False),
                },
            ),
            status.HTTP_404_NOT_FOUND: inline_serializer(
                name="StockAdjustmentProductNotFound",
                fields={"detail": serializers.CharField()},
            ),
        },
    )
    def post(self, request: Request, product_id: int) -> Response:
        product = get_object_or_404(Product, id=product_id)
        input_serializer = StockAdjustmentInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        quantity_delta = input_serializer.validated_data["quantity_delta"]
        reason = input_serializer.validated_data["reason"]

        # This keeps the quantity update and its history record atomic. It does
        # not prevent lost updates between concurrent requests; concurrency
        # control is intentionally deferred to the next round.
        with transaction.atomic():
            try:
                inventory = Inventory.objects.get(product=product)
            except Inventory.DoesNotExist:
                if quantity_delta < 0:
                    raise serializers.ValidationError(
                        {
                            "quantity_delta": [
                                "The adjustment would make inventory quantity negative."
                            ]
                        }
                    ) from None
                inventory = Inventory.objects.create(product=product, quantity=0)

            updated_quantity = inventory.quantity + quantity_delta
            if updated_quantity < 0:
                raise serializers.ValidationError(
                    {
                        "quantity_delta": [
                            "The adjustment would make inventory quantity negative."
                        ]
                    }
                )

            inventory.quantity = updated_quantity
            inventory.save(update_fields=["quantity", "updated_at"])
            adjustment = StockAdjustment.objects.create(
                inventory=inventory,
                quantity_delta=quantity_delta,
                reason=reason,
            )

        response_serializer = InventoryAdjustmentResponseSerializer(
            {
                "product": product.id,
                "quantity": inventory.quantity,
                "adjustment": adjustment,
            }
        )
        return Response(response_serializer.data, status=status.HTTP_200_OK)
