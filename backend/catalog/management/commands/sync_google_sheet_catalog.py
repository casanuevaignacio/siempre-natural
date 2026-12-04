import urllib.error

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from catalog.google_sheets import (
    GoogleSheetImportError,
    fetch_google_sheet_csv,
    import_google_sheet_csv,
)


class Command(BaseCommand):
    help = "Sincroniza productos, precios y costos desde Google Sheets."

    def add_arguments(self, parser):
        parser.add_argument("--sheet-id", help="ID de la hoja de cálculo.")
        parser.add_argument("--gid", help="ID de la pestaña que contiene el catálogo.")

    def handle(self, *args, **options):
        sheet_id = options["sheet_id"] or settings.GOOGLE_SHEETS_CATALOG_ID
        gid = options["gid"]
        if not sheet_id:
            raise CommandError(
                "Configura GOOGLE_SHEETS_CATALOG_ID o indica --sheet-id."
            )
        try:
            result = import_google_sheet_csv(fetch_google_sheet_csv(sheet_id, gid))
        except (
            DatabaseError,
            GoogleSheetImportError,
            OSError,
            TimeoutError,
            urllib.error.URLError,
        ) as exc:
            raise CommandError(f"No se pudo sincronizar Google Sheets: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Catálogo sincronizado: {result['products']} productos en "
                f"{result['categories']} categorías."
            )
        )
