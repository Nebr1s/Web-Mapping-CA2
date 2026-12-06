"""Place.opening_hours: OpenStreetMap's opening_hours tag. Also clears the Overpass cache (FetchedArea), so the
next `manage.py load_venues` (on container start) re-imports Dublin with the hours. Stored places are kept."""
from django.db import migrations, models


def clear_fetched_areas(apps, schema_editor):
    apps.get_model("places", "FetchedArea").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("places", "0006_place_added_by"),
    ]

    operations = [
        migrations.AddField(
            model_name="place",
            name="opening_hours",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.RunPython(clear_fetched_areas, migrations.RunPython.noop),
    ]
