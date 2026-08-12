from django.urls import path

from inventory.views import ProductInventoryView, StockAdjustmentView

urlpatterns = [
    path(
        "products/<int:product_id>/inventory/",
        ProductInventoryView.as_view(),
        name="product-inventory",
    ),
    path(
        "products/<int:product_id>/inventory/adjust/",
        StockAdjustmentView.as_view(),
        name="product-inventory-adjust",
    ),
]
