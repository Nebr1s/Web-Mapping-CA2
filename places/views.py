"""Views. For now only the single-page app shell; API viewsets get added here as features are built."""
from django.shortcuts import render


def index(request):
    """The app shell (templates/places/index.html). The map itself is drawn by static/app.js."""
    return render(request, "places/index.html")
