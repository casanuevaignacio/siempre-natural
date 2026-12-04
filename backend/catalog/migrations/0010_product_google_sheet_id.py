from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0009_wholesaleprice_closed_format_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="google_sheet_id",
            field=models.PositiveIntegerField(
                blank=True,
                editable=False,
                null=True,
                unique=True,
                verbose_name="ID del producto en Google Sheets",
            ),
        ),
    ]
