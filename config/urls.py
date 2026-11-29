from django.contrib import admin
from django.urls import include, path

# Top-level URL map. accounts/ gives Django's built-in login/logout views (template in templates/registration/).
urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("places.urls")),
]
