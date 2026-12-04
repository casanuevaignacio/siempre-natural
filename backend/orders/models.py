import uuid

from django.db import models

from accounts.models import CustomerAccount
from catalog.models import Product


class Order(models.Model):
    class OrderType(models.TextChoices):
        RETAIL = "retail", "Minorista"
        WHOLESALE = "wholesale", "Mayorista"

    class DeliveryMode(models.TextChoices):
        UNSPECIFIED = "", "Por coordinar"
        PICKUP = "pickup", "Retiro"
        SHIPPING = "shipping", "Despacho"

    class PackagingPreference(models.TextChoices):
        UNSPECIFIED = "", "No especificado (pedido anterior)"
        NO_PLASTIC = "no_plastic", "Envase sin plástico (opción sustentable)"
        PLASTIC = "plastic", "Bolsa plástica (ayuda a conservar mejor los productos)"

    class Status(models.TextChoices):
        RECEIVED = "received", "Recibido"
        CONFIRMED = "confirmed", "Confirmado"
        PREPARING = "preparing", "En preparación"
        COMPLETED = "completed", "Completado"
        CANCELLED = "cancelled", "Cancelado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField("fecha de creación", auto_now_add=True)
    order_type = models.CharField(
        "tipo de pedido",
        max_length=10,
        choices=OrderType.choices,
        default=OrderType.RETAIL,
    )
    customer_name = models.CharField("nombre del cliente", max_length=160)
    customer_phone = models.CharField("teléfono", max_length=32)
    customer_email = models.EmailField("correo electrónico", blank=True)
    customer = models.ForeignKey(
        CustomerAccount,
        on_delete=models.SET_NULL,
        related_name="orders",
        verbose_name="cuenta de cliente",
        blank=True,
        null=True,
    )
    customer_rut = models.CharField("RUT (opcional)", max_length=16, blank=True)
    delivery_mode = models.CharField(
        "modalidad de entrega",
        max_length=8,
        choices=DeliveryMode.choices,
        blank=True,
        default=DeliveryMode.UNSPECIFIED,
    )
    packaging_preference = models.CharField(
        "preferencia de empaque",
        max_length=10,
        choices=PackagingPreference.choices,
        default=PackagingPreference.UNSPECIFIED,
        blank=True,
    )
    delivery_address = models.CharField("dirección de despacho", max_length=250, blank=True)
    notes = models.CharField("indicaciones", max_length=500, blank=True)
    total = models.DecimalField("total", max_digits=14, decimal_places=0)
    status = models.CharField(
        "estado",
        max_length=12,
        choices=Status.choices,
        default=Status.RECEIVED,
    )
    completed_at = models.DateTimeField("fecha de completado", blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        permissions = [
            ("view_margin_report", "Puede ver el reporte de márgenes"),
        ]

    def __str__(self):
        return f"Pedido {self.id}"


class OrderItem(models.Model):
    class PricingTier(models.TextChoices):
        LEGACY = "legacy", "Precio histórico"
        PER_250G = "250g", "Tramo desde 250 g"
        PER_KILOGRAM = "kg", "Tramo por kilogramo"
        PER_UNIT = "unit", "Precio por presentación"

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="pedido",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="order_items",
        verbose_name="producto",
    )
    product_name = models.CharField("nombre del producto", max_length=160)
    format_label = models.CharField("formato pedido", max_length=80, blank=True)
    sale_unit = models.CharField("unidad de venta", max_length=8)
    unit_price = models.DecimalField(
        "precio unitario aplicado",
        max_digits=12,
        decimal_places=0,
    )
    pricing_tier = models.CharField(
        "tramo de precio aplicado",
        max_length=8,
        choices=PricingTier.choices,
        default=PricingTier.LEGACY,
    )
    quantity_grams = models.PositiveIntegerField("cantidad en gramos", default=0)
    quantity_units = models.PositiveIntegerField("cantidad de unidades", default=0)
    subtotal = models.DecimalField("subtotal", max_digits=14, decimal_places=0)
    unit_cost_snapshot = models.DecimalField(
        "costo unitario registrado",
        max_digits=14,
        decimal_places=4,
        blank=True,
        null=True,
    )
    cost_subtotal = models.DecimalField(
        "costo de productos",
        max_digits=14,
        decimal_places=0,
        blank=True,
        null=True,
    )

    class Meta:
        verbose_name = "producto del pedido"
        verbose_name_plural = "productos del pedido"

    def __str__(self):
        return self.product_name
