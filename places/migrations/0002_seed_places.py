"""Seed data: well-known Dublin places so the map and "Near me" work straight after `migrate`."""
from django.contrib.gis.geos import Point
from django.db import migrations

# (name, category, description, lat, lng)
PLACES = [
    ("Trinity College Dublin", "landmark", "Ireland's oldest university, home of the Book of Kells.", 53.3438, -6.2546),
    ("Dublin Castle", "landmark", "Seat of British rule in Ireland until 1922.", 53.3429, -6.2674),
    ("Christ Church Cathedral", "landmark", "Medieval cathedral founded around 1030.", 53.3434, -6.2711),
    ("St Patrick's Cathedral", "landmark", "Ireland's national cathedral.", 53.3395, -6.2715),
    ("Ha'penny Bridge", "landmark", "Cast-iron footbridge over the Liffey, 1816.", 53.3463, -6.2631),
    ("Guinness Storehouse", "museum", "The story of Guinness, with a rooftop bar.", 53.3419, -6.2867),
    ("Kilmainham Gaol", "museum", "Former prison, key site of Irish independence history.", 53.3419, -6.3097),
    ("National Museum of Ireland – Archaeology", "museum", "Bog bodies and Celtic gold.", 53.3404, -6.2547),
    ("National Gallery of Ireland", "museum", "Irish and European art, free entry.", 53.3409, -6.2525),
    ("Chester Beatty", "museum", "Manuscripts and art from around the world.", 53.3424, -6.2676),
    ("EPIC The Irish Emigration Museum", "museum", "Interactive museum of the Irish diaspora.", 53.3485, -6.2475),
    ("St Stephen's Green", "park", "Victorian park at the top of Grafton Street.", 53.3382, -6.2591),
    ("Merrion Square", "park", "Georgian square with the Oscar Wilde statue.", 53.3398, -6.2490),
    ("Iveagh Gardens", "park", "Quiet hidden garden behind Harcourt Street.", 53.3354, -6.2621),
    ("Phoenix Park", "park", "One of Europe's largest city parks, with wild deer.", 53.3559, -6.3298),
    ("Herbert Park", "park", "Edwardian park in Ballsbridge.", 53.3271, -6.2349),
    ("The Brazen Head", "pub", "Claims to be Ireland's oldest pub (1198).", 53.3449, -6.2764),
    ("The Temple Bar", "pub", "Famous red pub with live trad music.", 53.3455, -6.2643),
    ("Kehoe's", "pub", "Classic Victorian pub off Grafton Street.", 53.3412, -6.2598),
    ("The Long Hall", "pub", "Ornate Victorian bar on South Great George's Street.", 53.3425, -6.2652),
    ("Bewley's Grafton Street", "cafe", "Historic café with Harry Clarke stained glass.", 53.3411, -6.2600),
    ("Queen of Tarts", "cafe", "Bakery café near Dublin Castle.", 53.3441, -6.2670),
    ("The Woollen Mills", "restaurant", "Irish food by the Ha'penny Bridge.", 53.3466, -6.2634),
    ("Chapter One", "restaurant", "Michelin-starred restaurant on Parnell Square.", 53.3540, -6.2639),
]


def seed(apps, schema_editor):
    Place = apps.get_model("places", "Place")
    Place.objects.bulk_create(
        Place(name=n, category=c, description=d, location=Point(lng, lat, srid=4326)) for n, c, d, lat, lng in PLACES
    )


def unseed(apps, schema_editor):
    apps.get_model("places", "Place").objects.filter(name__in=[p[0] for p in PLACES]).delete()


class Migration(migrations.Migration):
    dependencies = [("places", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
