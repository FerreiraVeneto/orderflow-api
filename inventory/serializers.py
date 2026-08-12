from rest_framework import serializers

from inventory.models import Inventory, StockAdjustment


class InventorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Inventory
        fields = ["id", "product", "quantity", "created_at", "updated_at"]
        read_only_fields = fields


class StockAdjustmentInputSerializer(serializers.Serializer):
    quantity_delta = serializers.IntegerField()
    reason = serializers.CharField(
        max_length=255, allow_blank=False, trim_whitespace=True
    )

    def validate_quantity_delta(self, value: int) -> int:
        if value == 0:
            raise serializers.ValidationError("Quantity delta cannot be zero.")
        return value


class StockAdjustmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockAdjustment
        fields = ["id", "quantity_delta", "reason", "created_at"]
        read_only_fields = fields


class InventoryAdjustmentResponseSerializer(serializers.Serializer):
    product = serializers.IntegerField(read_only=True)
    quantity = serializers.IntegerField(read_only=True, min_value=0)
    adjustment = StockAdjustmentSerializer(read_only=True)
