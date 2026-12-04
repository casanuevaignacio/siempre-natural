import csv
import logging
import re
import unicodedata
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from io import StringIO

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.utils.text import slugify

from .models import Category, Product, WholesalePrice


logger = logging.getLogger(__name__)
WHOLESALE_PRICE_LIST = "Lista mayorista Google Sheets"
MAX_CSV_BYTES = 5 * 1024 * 1024
SHEET_HEADERS = {
    "google_sheet_id": ("id producto",),
    "identifier": ("identificador",),
    "product": ("producto",),
    "category": ("categoria",),
    "sale_unit": ("unidad de venta",),
    "price_100g": ("precio minorista 100 g",),
    "price_250g": ("minorista venta 250 g",),
    "price_500g": ("precio minorista desde 500g",),
    "price": ("precio kilo minorista",),
    "wholesale_price": (
        "precio mayorista desde 1 kilo clp)",
        "precio mayorista desde 1 kilo clp",
    ),
    "wholesale_price_250g": ("precio mayorista desde 250 g (clp)",),
    "wholesale_price_5kg": ("precio mayorista por 5k",),
    "wholesale_price_10kg": ("precio mayorista por 10k",),
    "closed_price": ("formarto cerrado", "formato cerrado"),
    "closed_format": ("kilos formatos", "formato kilos"),
    "current_unit_cost": ("costo actual por kg/unidad (clp)",),
}


class GoogleSheetImportError(ValueError):
    pass


def _header_key(value):
    normalized = unicodedata.normalize("NFKD", str(value or "").strip().casefold())
    without_accents = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", without_accents)


def _sheet_decimal(value, label, row_number, *, allow_decimal=False):
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.upper().startswith("NO "):
        return None
    if raw.startswith("#"):
        raise GoogleSheetImportError(
            f"{label} contiene un error de fórmula en la fila {row_number}."
        )

    normalized = raw.replace("\u00a0", "").replace(" ", "")
    normalized = normalized.replace("$", "").replace(".", "").replace(",", ".")
    try:
        number = Decimal(normalized)
    except InvalidOperation as exc:
        raise GoogleSheetImportError(
            f"{label} no es válido en la fila {row_number}."
        ) from exc
    if not number.is_finite() or number < 0:
        raise GoogleSheetImportError(
            f"{label} no es válido en la fila {row_number}."
        )
    if number == 0:
        return None
    if not allow_decimal and number != number.to_integral_value():
        raise GoogleSheetImportError(
            f"{label} debe ser un importe entero en la fila {row_number}."
        )
    return number


def parse_google_sheet_csv(content):
    reader = csv.DictReader(StringIO(content))
    if not reader.fieldnames:
        raise GoogleSheetImportError("La hoja no contiene encabezados.")

    headers = {_header_key(header): header for header in reader.fieldnames}
    column_names = {}
    for field, aliases in SHEET_HEADERS.items():
        match = next(
            (
                headers[alias]
                for alias in aliases
                if alias in headers
            ),
            None,
        )
        if match is None:
            raise GoogleSheetImportError(
                f"Falta la columna requerida para {field} en la hoja."
            )
        column_names[field] = match

    rows = []
    seen_ids = {}
    seen_slugs = set()
    for row_number, row in enumerate(reader, start=2):
        product_name = (row.get(column_names["product"]) or "").strip()
        identifier = (row.get(column_names["identifier"]) or "").strip()
        category_name = (row.get(column_names["category"]) or "").strip()
        raw_sheet_id = (row.get(column_names["google_sheet_id"]) or "").strip()
        if not any((product_name, identifier, category_name)):
            continue
        if not all((product_name, identifier, category_name, raw_sheet_id)):
            raise GoogleSheetImportError(
                f"Falta el ID, identificador, nombre o categoría en la fila "
                f"{row_number}."
            )

        try:
            google_sheet_id = int(raw_sheet_id)
        except ValueError as exc:
            raise GoogleSheetImportError(
                f"El ID de producto no es válido en la fila {row_number}."
            ) from exc
        if google_sheet_id < 1:
            raise GoogleSheetImportError(
                f"El ID de producto debe ser positivo en la fila {row_number}."
            )
        if len(product_name) > 160 or len(category_name) > 100:
            raise GoogleSheetImportError(
                f"El nombre o categoría excede el largo permitido en la fila "
                f"{row_number}."
            )

        product_slug = slugify(identifier)
        category_slug = slugify(category_name)
        if not product_slug or not category_slug:
            raise GoogleSheetImportError(
                f"El identificador o categoría no es válido en la fila {row_number}."
            )
        if google_sheet_id in seen_ids:
            raise GoogleSheetImportError(
                f"El ID de producto {google_sheet_id} está repetido en las filas "
                f"{seen_ids[google_sheet_id]} y {row_number}."
            )
        if product_slug in seen_slugs:
            raise GoogleSheetImportError(
                f"El identificador del producto está repetido en la fila {row_number}."
            )
        seen_ids[google_sheet_id] = row_number
        seen_slugs.add(product_slug)

        raw_unit = (row.get(column_names["sale_unit"]) or "").strip().casefold()
        sale_unit_by_name = {
            "kilogramo": Product.SaleUnit.KILOGRAM,
            "kilogramos": Product.SaleUnit.KILOGRAM,
            "kg": Product.SaleUnit.KILOGRAM,
            "unidad": Product.SaleUnit.UNIT,
            "unidades": Product.SaleUnit.UNIT,
        }
        sale_unit = sale_unit_by_name.get(raw_unit)
        if sale_unit is None:
            raise GoogleSheetImportError(
                f"La unidad de venta no es válida en la fila {row_number}."
            )

        prices = {
            field: _sheet_decimal(
                row.get(column_names[column]),
                label,
                row_number,
            )
            for field, column, label in (
                ("price_100g", "price_100g", "El precio minorista desde 100 g"),
                ("price_250g", "price_250g", "El precio minorista desde 250 g"),
                ("price_500g", "price_500g", "El precio minorista desde 500 g"),
                ("price", "price", "El precio minorista por kilo"),
                ("wholesale_price", "wholesale_price", "El precio mayorista por kilo"),
                (
                    "wholesale_price_250g",
                    "wholesale_price_250g",
                    "El precio mayorista desde 250 g",
                ),
                ("wholesale_price_5kg", "wholesale_price_5kg", "El precio mayorista por 5 kg"),
                ("wholesale_price_10kg", "wholesale_price_10kg", "El precio mayorista por 10 kg"),
                ("closed_price", "closed_price", "El precio mayorista de formato cerrado"),
            )
        }
        cost = _sheet_decimal(
            row.get(column_names["current_unit_cost"]),
            "El costo actual",
            row_number,
            allow_decimal=True,
        )
        closed_format = (
            row.get(column_names["closed_format"]) or ""
        ).strip()
        if closed_format == "0":
            closed_format = ""
        if bool(prices["closed_price"]) != bool(closed_format):
            raise GoogleSheetImportError(
                f"El precio y el formato cerrado deben ir juntos en la fila "
                f"{row_number}."
            )
        if closed_format and not re.fullmatch(
            r"\d+(?:[.,]\d+)?\s*[kKuU]", closed_format
        ):
            raise GoogleSheetImportError(
                f"El formato cerrado no es válido en la fila {row_number}."
            )

        rows.append(
            {
                "google_sheet_id": google_sheet_id,
                "product_slug": product_slug,
                "category_slug": category_slug,
                "product_name": product_name,
                "category_name": category_name,
                "sale_unit": sale_unit,
                "package_label": "",
                "price": prices["price"],
                "price_100g": prices["price_100g"],
                "price_250g": prices["price_250g"],
                "price_500g": prices["price_500g"],
                "current_unit_cost": cost,
                "wholesale_price": prices["wholesale_price"],
                "wholesale_price_250g": prices["wholesale_price_250g"],
                "wholesale_price_5kg": prices["wholesale_price_5kg"],
                "wholesale_price_10kg": prices["wholesale_price_10kg"],
                "closed_price": prices["closed_price"],
                "closed_format": closed_format,
            }
        )

    if not rows:
        raise GoogleSheetImportError("La hoja no contiene productos válidos.")
    return rows


def _package_label(product_name, existing_label=""):
    match = re.search(
        r"(\d+(?:[.,]\d+)?\s*(?:kg|g|ml|cc|lt|l|un|u))\s*$",
        product_name,
        re.IGNORECASE,
    )
    if match:
        return match.group(1)
    return existing_label or "unidad"


@transaction.atomic
def import_google_sheet_csv(content):
    rows = parse_google_sheet_csv(content)
    existing_by_source_id = {
        product.google_sheet_id: product
        for product in Product.objects.select_related("category").filter(
            google_sheet_id__isnull=False
        )
    }
    categories = {}
    existing_categories = {
        category.slug: category for category in Category.objects.all()
    }
    existing_categories_by_name = {
        category.name: category for category in existing_categories.values()
    }
    imported_product_ids = set()
    imported_category_slugs = set()

    for row in rows:
        category_slug = row["category_slug"]
        category = categories.get(category_slug)
        if category is None:
            category = existing_categories.get(category_slug)
            if category is None:
                category = existing_categories_by_name.get(row["category_name"])
            if category is None:
                category = Category.objects.create(
                    slug=category_slug,
                    name=row["category_name"],
                    is_active=True,
                )
            category.slug = category_slug
            category.name = row["category_name"]
            category.is_active = True
            category.save(update_fields=["slug", "name", "is_active"])
            existing_categories[category_slug] = category
            existing_categories_by_name[row["category_name"]] = category
            categories[category_slug] = category
            imported_category_slugs.add(category_slug)

        product = existing_by_source_id.get(row["google_sheet_id"])
        if product is None:
            product = Product.objects.filter(slug=row["product_slug"]).first()
        if product is not None and product.google_sheet_id not in (
            None,
            row["google_sheet_id"],
        ):
            raise GoogleSheetImportError(
                f"El identificador {row['product_slug']!r} ya pertenece a otro "
                "producto de la hoja."
            )

        if product is None:
            product = Product(
                slug=row["product_slug"],
                name=row["product_name"],
                category=category,
            )
        else:
            slug_collision = Product.objects.filter(
                slug=row["product_slug"]
            ).exclude(pk=product.pk).exists()
            if slug_collision:
                raise GoogleSheetImportError(
                    f"El identificador {row['product_slug']!r} ya está en uso."
                )
            product.slug = row["product_slug"]
            product.name = row["product_name"]
            product.category = category

        product.google_sheet_id = row["google_sheet_id"]
        product.sale_unit = row["sale_unit"]
        product.package_label = (
            _package_label(row["product_name"], product.package_label)
            if row["sale_unit"] == Product.SaleUnit.UNIT
            else ""
        )
        product.price = row["price"]
        product.price_100g = row["price_100g"]
        product.price_250g = row["price_250g"]
        product.price_500g = row["price_500g"]
        product.current_unit_cost = row["current_unit_cost"]
        product.is_active = bool(product.price)
        product.is_available = bool(product.price)
        product.save()
        imported_product_ids.add(product.pk)
        existing_by_source_id[row["google_sheet_id"]] = product

        price_unit = (
            WholesalePrice.PriceUnit.PACKAGE
            if product.sale_unit == Product.SaleUnit.UNIT
            else WholesalePrice.PriceUnit.KILOGRAM
        )
        wholesale_price, _ = WholesalePrice.objects.update_or_create(
            product=product,
            price_list=WHOLESALE_PRICE_LIST,
            defaults={
                "name_override": product.name,
                "price": row["wholesale_price"],
                "price_250g": row["wholesale_price_250g"],
                "price_5kg": row["wholesale_price_5kg"],
                "price_10kg": row["wholesale_price_10kg"],
                "closed_price": row["closed_price"],
                "closed_format": row["closed_format"],
                "price_unit": price_unit,
                "package_label": (
                    product.package_label
                    if price_unit == WholesalePrice.PriceUnit.PACKAGE
                    else ""
                ),
            },
        )
        try:
            wholesale_price.full_clean()
        except ValidationError as exc:
            raise GoogleSheetImportError(
                f"Los precios mayoristas de {product.name!r} no son válidos: {exc}"
            ) from exc

    Product.objects.exclude(pk__in=imported_product_ids).update(
        is_active=False,
        is_available=False,
    )
    Category.objects.exclude(slug__in=imported_category_slugs).update(
        is_active=False
    )
    WholesalePrice.objects.filter(price_list=WHOLESALE_PRICE_LIST).exclude(
        product_id__in=imported_product_ids
    ).delete()
    return {
        "products": len(rows),
        "categories": len(categories),
    }


def fetch_google_sheet_csv(sheet_id=None, gid=None):
    sheet_id = sheet_id or settings.GOOGLE_SHEETS_CATALOG_ID
    gid = str(settings.GOOGLE_SHEETS_CATALOG_GID if gid is None else gid)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sheet_id):
        raise GoogleSheetImportError("El ID de Google Sheets no es válido.")
    if not gid.isdigit():
        raise GoogleSheetImportError("El ID de la pestaña de Google Sheets no es válido.")

    url = (
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/export"
        f"?format=csv&gid={gid}"
    )
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "siempre-natural-catalog-sync/1.0"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        content = response.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise GoogleSheetImportError("La hoja supera el tamaño máximo permitido.")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise GoogleSheetImportError("La hoja no está codificada como UTF-8.") from exc


def sync_catalog_from_google_sheet():
    sheet_id = settings.GOOGLE_SHEETS_CATALOG_ID
    if not sheet_id:
        return False

    interval = max(30, settings.GOOGLE_SHEETS_CATALOG_REFRESH_SECONDS)
    cache_key = f"google-sheet-catalog-sync:{sheet_id}"
    lock_key = f"{cache_key}:lock"
    if cache.get(cache_key):
        return False
    if not cache.add(lock_key, True, timeout=60):
        return False

    try:
        result = import_google_sheet_csv(fetch_google_sheet_csv(sheet_id))
    except (
        DatabaseError,
        GoogleSheetImportError,
        OSError,
        TimeoutError,
        urllib.error.URLError,
    ):
        cache.set(cache_key, True, timeout=min(interval, 30))
        logger.exception(
            "No se pudo sincronizar el catálogo desde Google Sheets; "
            "se conservan los últimos datos cargados."
        )
        return False
    finally:
        cache.delete(lock_key)

    cache.set(cache_key, True, timeout=interval)
    logger.info(
        "Catálogo sincronizado desde Google Sheets: %s productos y %s categorías.",
        result["products"],
        result["categories"],
    )
    return True
