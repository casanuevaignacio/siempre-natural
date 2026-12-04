import re
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from rest_framework import serializers

from accounts.models import CustomerAccount
from catalog.google_sheets import WHOLESALE_PRICE_LIST
from catalog.models import Product, WholesalePrice
from .models import Order, OrderItem


class RequestedOrderItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity_grams = serializers.IntegerField(min_value=1, required=False, default=0)
    quantity_units = serializers.IntegerField(min_value=1, required=False, default=0)

    def validate(self, attrs):
        grams = attrs["quantity_grams"]
        units = attrs["quantity_units"]
        if bool(grams) == bool(units):
            raise serializers.ValidationError(
                "Indica una cantidad positiva en gramos o en unidades, no ambas."
            )
        return attrs


class OrderCreateSerializer(serializers.Serializer):
    customer_name = serializers.CharField(max_length=160)
    customer_phone = serializers.RegexField(r"^[+0-9()\-\s]{8,32}$")
    customer_email = serializers.EmailField()
    customer_rut = serializers.CharField(max_length=16, required=False, allow_blank=True)
    delivery_mode = serializers.ChoiceField(choices=Order.DeliveryMode.choices)
    packaging_preference = serializers.ChoiceField(
        choices=(
            (
                Order.PackagingPreference.NO_PLASTIC,
                Order.PackagingPreference.NO_PLASTIC.label,
            ),
            (
                Order.PackagingPreference.PLASTIC,
                Order.PackagingPreference.PLASTIC.label,
            ),
        ),
    )
    delivery_address = serializers.CharField(
        max_length=250,
        required=False,
        allow_blank=True,
    )
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)
    items = RequestedOrderItemSerializer(many=True, allow_empty=False)

    def validate_customer_phone(self, value):
        digits = re.sub(r"\D", "", value)
        if not 8 <= len(digits) <= 15:
            raise serializers.ValidationError(
                "Ingresa un teléfono de contacto válido."
            )
        return f"+{digits}" if value.strip().startswith("+") else digits

    def validate(self, attrs):
        request = self.context.get("request")
        account = (
            CustomerAccount.objects.filter(user=request.user).first()
            if request and request.user.is_authenticated
            else None
        )
        if account:
            attrs["customer"] = account
            attrs["customer_email"] = account.email
        else:
            attrs["customer_email"] = attrs["customer_email"].strip().casefold()

        if attrs["delivery_mode"] == Order.DeliveryMode.SHIPPING:
            if not attrs.get("delivery_address", "").strip():
                raise serializers.ValidationError(
                    {"delivery_address": "Indica la dirección para el despacho."}
                )
        else:
            attrs["delivery_address"] = ""

        product_ids = [item["product_id"] for item in attrs["items"]]
        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError(
                {"items": "Cada producto debe aparecer una sola vez en el pedido."}
            )
        products = Product.objects.filter(
            id__in=product_ids,
            is_active=True,
            is_available=True,
            price__isnull=False,
            category__is_active=True,
        )
        product_map = {product.id: product for product in products}
        if len(product_map) != len(set(product_ids)):
            raise serializers.ValidationError(
                {"items": "Uno o más productos ya no están disponibles."}
            )

        for item in attrs["items"]:
            product = product_map[item["product_id"]]
            has_grams = bool(item["quantity_grams"])
            if (product.sale_unit == Product.SaleUnit.KILOGRAM) != has_grams:
                raise serializers.ValidationError(
                    {"items": f"La cantidad no coincide con la unidad de {product.name}."}
                )
            if has_grams and item["quantity_grams"] < product.minimum_grams:
                raise serializers.ValidationError(
                    {
                        "items": (
                            f"La cantidad mínima de {product.name} es "
                            f"{product.minimum_grams} g."
                        )
                    }
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        requested_items = validated_data.pop("items")
        product_ids = [item["product_id"] for item in requested_items]
        products = Product.objects.select_for_update().filter(
            id__in=product_ids,
            is_active=True,
            is_available=True,
            price__isnull=False,
            category__is_active=True,
        )
        product_map = {product.id: product for product in products}
        if len(product_map) != len(set(product_ids)):
            raise serializers.ValidationError(
                {"items": "Uno o más productos ya no están disponibles."}
            )

        order = Order.objects.create(total=0, **validated_data)
        total = 0
        order_items = []

        for requested in requested_items:
            product = product_map[requested["product_id"]]
            grams = requested["quantity_grams"]
            units = requested["quantity_units"]
            has_grams = bool(grams)
            if (product.sale_unit == Product.SaleUnit.KILOGRAM) != has_grams:
                raise serializers.ValidationError(
                    {"items": f"La cantidad no coincide con la unidad de {product.name}."}
                )
            unit_price, pricing_tier, subtotal = product.quote_for(
                grams=grams,
                units=units,
            )
            total += subtotal
            order_items.append(
                OrderItem(
                    order=order,
                    product=product,
                    product_name=product.name,
                    sale_unit=product.sale_unit,
                    unit_price=unit_price,
                    pricing_tier=pricing_tier,
                    quantity_grams=grams,
                    quantity_units=units,
                    subtotal=subtotal,
                )
            )

        OrderItem.objects.bulk_create(order_items)
        order.total = total
        order.save(update_fields=["total"])
        return order


class RequestedWholesaleOrderItemSerializer(serializers.Serializer):
    wholesale_price_id = serializers.IntegerField(min_value=1)
    option = serializers.ChoiceField(
        choices=("base", "250g", "5kg", "10kg", "closed"),
    )
    quantity = serializers.IntegerField(min_value=1)


def _wholesale_item_snapshot(wholesale_price, option, quantity):
    is_weighted = wholesale_price.price_unit == WholesalePrice.PriceUnit.KILOGRAM
    weighted_tier = (
        OrderItem.PricingTier.PER_KILOGRAM
        if is_weighted
        else OrderItem.PricingTier.PER_UNIT
    )

    if option == "base":
        if wholesale_price.price is None:
            raise serializers.ValidationError(
                f"{wholesale_price.product.name} no tiene precio base."
            )
        unit_price = wholesale_price.price
        if is_weighted:
            quantity_grams = 1000 * quantity
            quantity_units = 0
            format_label = "1 kg"
        else:
            quantity_grams = 0
            quantity_units = quantity
            format_label = wholesale_price.package_label or "1 unidad"
        pricing_tier = weighted_tier
        subtotal = unit_price * quantity
    elif option == "250g":
        if not is_weighted or wholesale_price.price_250g is None:
            raise serializers.ValidationError(
                f"{wholesale_price.product.name} no tiene ese formato mayorista."
            )
        unit_price = wholesale_price.price_250g
        quantity_grams = 250 * quantity
        quantity_units = 0
        pricing_tier = OrderItem.PricingTier.PER_250G
        format_label = "250 g"
        subtotal = unit_price * quantity
    elif option in ("5kg", "10kg"):
        if not is_weighted:
            raise serializers.ValidationError(
                f"{wholesale_price.product.name} no tiene ese formato mayorista."
            )
        unit_price = (
            wholesale_price.price_5kg if option == "5kg" else wholesale_price.price_10kg
        )
        if unit_price is None:
            raise serializers.ValidationError(
                f"{wholesale_price.product.name} no tiene ese formato mayorista."
            )
        grams_per_package = 5000 if option == "5kg" else 10000
        quantity_grams = grams_per_package * quantity
        quantity_units = 0
        pricing_tier = OrderItem.PricingTier.PER_KILOGRAM
        format_label = "5 kg" if option == "5kg" else "10 kg"
        subtotal = unit_price * Decimal(grams_per_package) / Decimal(1000) * quantity
    else:
        if wholesale_price.closed_price is None:
            raise serializers.ValidationError(
                f"{wholesale_price.product.name} no tiene formato cerrado."
            )
        match = re.fullmatch(
            r"(\d+(?:[.,]\d+)?)\s*([kKuU])",
            wholesale_price.closed_format.strip(),
        )
        if not match:
            raise serializers.ValidationError(
                f"El formato cerrado de {wholesale_price.product.name} no es válido."
            )
        package_size = Decimal(match.group(1).replace(",", "."))
        if match.group(2).casefold() == "k":
            grams_per_package = package_size * Decimal(1000)
            if grams_per_package != grams_per_package.to_integral_value():
                raise serializers.ValidationError(
                    f"El formato cerrado de {wholesale_price.product.name} no es válido."
                )
            quantity_grams = int(grams_per_package) * quantity
            quantity_units = 0
            pricing_tier = OrderItem.PricingTier.PER_KILOGRAM
            format_label = f"Cerrado · {package_size.normalize()} kg"
            subtotal = (
                wholesale_price.closed_price * package_size * quantity
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        else:
            if package_size != package_size.to_integral_value():
                raise serializers.ValidationError(
                    f"El formato cerrado de {wholesale_price.product.name} no es válido."
                )
            quantity_grams = 0
            quantity_units = int(package_size) * quantity
            pricing_tier = OrderItem.PricingTier.PER_UNIT
            format_label = f"Cerrado · {int(package_size)} unidades"
            subtotal = wholesale_price.closed_price * package_size * quantity
        unit_price = wholesale_price.closed_price

    if quantity_grams > 2_147_483_647 or quantity_units > 2_147_483_647:
        raise serializers.ValidationError("La cantidad solicitada es demasiado grande.")
    if subtotal > Decimal("99999999999999"):
        raise serializers.ValidationError("El subtotal solicitado es demasiado grande.")

    return {
        "sale_unit": (
            Product.SaleUnit.KILOGRAM
            if is_weighted
            else Product.SaleUnit.UNIT
        ),
        "unit_price": unit_price,
        "pricing_tier": pricing_tier,
        "format_label": format_label,
        "quantity_grams": quantity_grams,
        "quantity_units": quantity_units,
        "subtotal": subtotal,
    }


class WholesaleOrderCreateSerializer(serializers.Serializer):
    customer_name = serializers.CharField(max_length=160)
    customer_phone = serializers.RegexField(r"^[+0-9()\-\s]{8,32}$")
    customer_email = serializers.EmailField(required=False, allow_blank=True)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)
    items = RequestedWholesaleOrderItemSerializer(many=True, allow_empty=False)

    def validate_customer_phone(self, value):
        digits = re.sub(r"\D", "", value)
        if not 8 <= len(digits) <= 15:
            raise serializers.ValidationError(
                "Ingresa un teléfono de contacto válido."
            )
        return f"+{digits}" if value.strip().startswith("+") else digits

    def validate(self, attrs):
        attrs["customer_name"] = attrs["customer_name"].strip()
        attrs["customer_email"] = attrs.get("customer_email", "").strip().casefold()
        attrs["notes"] = attrs.get("notes", "").strip()
        if not attrs["customer_name"]:
            raise serializers.ValidationError(
                {"customer_name": "Indica el nombre del cliente."}
            )

        requested_items = attrs["items"]
        keys = [
            (item["wholesale_price_id"], item["option"])
            for item in requested_items
        ]
        if len(keys) != len(set(keys)):
            raise serializers.ValidationError(
                {"items": "Cada formato debe aparecer una sola vez en el pedido."}
            )
        price_ids = {price_id for price_id, _ in keys}
        prices = WholesalePrice.objects.filter(
            id__in=price_ids,
            price_list=WHOLESALE_PRICE_LIST,
        ).select_related("product")
        price_map = {price.pk: price for price in prices}
        if len(price_map) != len(price_ids):
            raise serializers.ValidationError(
                {"items": "Uno o más precios mayoristas ya no están disponibles."}
            )
        for item in requested_items:
            _wholesale_item_snapshot(
                price_map[item["wholesale_price_id"]],
                item["option"],
                item["quantity"],
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        requested_items = validated_data.pop("items")
        price_ids = {item["wholesale_price_id"] for item in requested_items}
        prices = WholesalePrice.objects.select_for_update().filter(
            id__in=price_ids,
            price_list=WHOLESALE_PRICE_LIST,
        ).select_related("product")
        price_map = {price.pk: price for price in prices}
        if len(price_map) != len(price_ids):
            raise serializers.ValidationError(
                {"items": "Uno o más precios mayoristas ya no están disponibles."}
            )

        order = Order.objects.create(
            order_type=Order.OrderType.WHOLESALE,
            delivery_mode=Order.DeliveryMode.UNSPECIFIED,
            total=0,
            **validated_data,
        )
        total = Decimal(0)
        order_items = []
        for requested in requested_items:
            wholesale_price = price_map[requested["wholesale_price_id"]]
            snapshot = _wholesale_item_snapshot(
                wholesale_price,
                requested["option"],
                requested["quantity"],
            )
            total += snapshot["subtotal"]
            order_items.append(
                OrderItem(
                    order=order,
                    product=wholesale_price.product,
                    product_name=(
                        wholesale_price.name_override or wholesale_price.product.name
                    ),
                    **snapshot,
                )
            )
        if total > Decimal("99999999999999"):
            raise serializers.ValidationError(
                {"items": "El total del pedido es demasiado grande."}
            )
        OrderItem.objects.bulk_create(order_items)
        order.total = total
        order.save(update_fields=["total"])
        return order


class OrderCreatedSerializer(serializers.ModelSerializer):
    packaging_preference = serializers.CharField(
        source="get_packaging_preference_display",
    )

    class Meta:
        model = Order
        fields = (
            "id",
            "created_at",
            "total",
            "status",
            "order_type",
            "packaging_preference",
        )
