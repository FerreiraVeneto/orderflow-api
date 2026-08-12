from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Product
from inventory.models import Inventory, StockAdjustment
from orders.models import Order, OrderItem
from orders.serializers import OrderCreateSerializer, OrderSerializer


class OrderConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "order_conflict"


class OrderListCreateView(APIView):
    @extend_schema(
        summary="List orders",
        responses={status.HTTP_200_OK: OrderSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        orders = Order.objects.prefetch_related("items").all()
        return Response(OrderSerializer(orders, many=True).data)

    @extend_schema(
        summary="Create order",
        request=OrderCreateSerializer,
        responses={
            status.HTTP_201_CREATED: OrderSerializer,
            status.HTTP_400_BAD_REQUEST: inline_serializer(
                name="OrderValidationError",
                fields={"items": serializers.ListField(required=False)},
            ),
            status.HTTP_409_CONFLICT: inline_serializer(
                name="OrderConflictError",
                fields={"detail": serializers.CharField()},
            ),
        },
    )
    def post(self, request: Request) -> Response:
        with transaction.atomic():
            input_serializer = OrderCreateSerializer(data=request.data)
            input_serializer.is_valid(raise_exception=True)
            items = input_serializer.validated_data["items"]
            product_ids = sorted(item["product_id"] for item in items)

            products_by_id = Product.objects.in_bulk(product_ids)
            missing_product_ids = [
                product_id
                for product_id in product_ids
                if product_id not in products_by_id
            ]
            if missing_product_ids:
                raise serializers.ValidationError(
                    {"items": [f"Product {missing_product_ids[0]} does not exist."]}
                )

            inactive_product_ids = [
                product_id
                for product_id in product_ids
                if not products_by_id[product_id].is_active
            ]
            if inactive_product_ids:
                raise serializers.ValidationError(
                    {"items": [f"Product {inactive_product_ids[0]} is inactive."]}
                )

            # Lock every inventory in a stable order before the first write to
            # reduce deadlock risk between multi-product orders.
            locked_inventories = list(
                Inventory.objects.select_for_update()
                .filter(product_id__in=product_ids)
                .order_by("product_id")
            )
            inventories_by_product_id = {
                inventory.product_id: inventory for inventory in locked_inventories
            }

            if len(locked_inventories) != len(product_ids):
                missing_inventory_ids = [
                    product_id
                    for product_id in product_ids
                    if product_id not in inventories_by_product_id
                ]
                raise OrderConflict(
                    f"Product {missing_inventory_ids[0]} has no inventory."
                )

            quantities_by_product_id = {
                item["product_id"]: item["quantity"] for item in items
            }
            for product_id in product_ids:
                inventory = inventories_by_product_id[product_id]
                requested_quantity = quantities_by_product_id[product_id]
                if inventory.quantity < requested_quantity:
                    raise OrderConflict(f"Insufficient stock for product {product_id}.")

            total_amount = sum(
                (
                    products_by_id[item["product_id"]].price * item["quantity"]
                    for item in items
                ),
                start=Decimal("0.00"),
            )
            order = Order.objects.create(total_amount=total_amount)

            for item in items:
                product = products_by_id[item["product_id"]]
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=item["quantity"],
                    unit_price=product.price,
                )

            for item in items:
                inventory = inventories_by_product_id[item["product_id"]]
                inventory.quantity -= item["quantity"]
                inventory.save(update_fields=["quantity", "updated_at"])

            for item in items:
                StockAdjustment.objects.create(
                    inventory=inventories_by_product_id[item["product_id"]],
                    quantity_delta=-item["quantity"],
                    reason=f"order:{order.id}",
                )

        return Response(
            OrderSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )


class OrderDetailView(APIView):
    @extend_schema(
        summary="Get order",
        responses={
            status.HTTP_200_OK: OrderSerializer,
            status.HTTP_404_NOT_FOUND: inline_serializer(
                name="OrderNotFound",
                fields={"detail": serializers.CharField()},
            ),
        },
    )
    def get(self, request: Request, order_id: int) -> Response:
        order = get_object_or_404(
            Order.objects.prefetch_related("items"),
            id=order_id,
        )
        return Response(OrderSerializer(order).data)
