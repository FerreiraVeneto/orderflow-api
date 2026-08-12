from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from catalog.models import Product

not_whitespace_only = RegexValidator(
    regex=r"\S",
    message="This field cannot contain only whitespace.",
)


class Inventory(models.Model):
    product = models.OneToOneField(
        Product,
        on_delete=models.PROTECT,
        related_name="inventory",
    )
    quantity = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0),
                name="inventory_quantity_gte_zero",
            )
        ]

    def __str__(self) -> str:
        return f"Inventory for product {self.product_id}"


class StockAdjustment(models.Model):
    inventory = models.ForeignKey(
        Inventory,
        on_delete=models.PROTECT,
        related_name="adjustments",
    )
    quantity_delta = models.IntegerField()
    reason = models.CharField(
        max_length=255,
        validators=[not_whitespace_only],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(quantity_delta=0),
                name="stock_adjustment_delta_nonzero",
            )
        ]

    def __str__(self) -> str:
        return f"Adjustment {self.quantity_delta} for inventory {self.inventory_id}"
