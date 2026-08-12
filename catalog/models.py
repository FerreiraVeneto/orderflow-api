from decimal import Decimal

from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

not_whitespace_only = RegexValidator(
    regex=r"\S",
    message="This field cannot contain only whitespace.",
)


class Category(models.Model):
    name = models.CharField(max_length=120, validators=[not_whitespace_only])
    slug = models.SlugField(max_length=140, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField(max_length=160, validators=[not_whitespace_only])
    slug = models.SlugField(max_length=180, unique=True)
    sku = models.CharField(
        max_length=64,
        unique=True,
        validators=[not_whitespace_only],
    )
    description = models.TextField(blank=True, default="")
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="product_price_gte_zero",
            )
        ]

    def __str__(self) -> str:
        return self.name
