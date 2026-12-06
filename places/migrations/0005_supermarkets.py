"""Adds supermarkets (OSM shop=supermarket) as a category.
Also clears the Overpass cache (FetchedArea): areas fetched before had no supermarkets, so they must be fetched again.
`manage.py load_venues` does that on the next container start. Stored places are kept (re-imports update them)."""
from django.db import migrations, models


def clear_fetched_areas(apps, schema_editor):
    apps.get_model("places", "FetchedArea").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("places", "0004_venues_only"),
    ]

    operations = [
        migrations.AlterField(
            model_name="place",
            name="category",
            field=models.CharField(
                choices=[("cafe", "Café"), ("pub", "Pub"), ("restaurant", "Restaurant"), ("supermarket", "Supermarket")],
                max_length=20,
            ),
        ),
        migrations.RunPython(clear_fetched_areas, migrations.RunPython.noop),
    ]
