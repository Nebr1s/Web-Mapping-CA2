"""Venues only: the app now shows food & drink venues (cafés, pubs, restaurants).
Deletes the museums, parks and landmarks (seeded or imported from OpenStreetMap) and narrows the category choices."""
from django.db import migrations, models

VENUES = ["cafe", "pub", "restaurant"]


def delete_non_venues(apps, schema_editor):
    apps.get_model("places", "Place").objects.exclude(category__in=VENUES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("places", "0003_fetchedarea_neighbourhood_place_osm_id"),
    ]

    operations = [
        # Reverse is a no-op: the deleted rows can't be brought back (re-importing needs the old Overpass query)
        migrations.RunPython(delete_non_venues, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="place",
            name="category",
            field=models.CharField(
                choices=[("cafe", "Café"), ("pub", "Pub"), ("restaurant", "Restaurant")], max_length=20
            ),
        ),
    ]
