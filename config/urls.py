from django.contrib import admin
from django.urls import include, path

from places.views import signup

# Top-level URL map. accounts/ gives Django's built-in login/logout views plus our sign-up page
# (templates in templates/registration/).
urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/signup/", signup, name="signup"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("places.urls")),
]
