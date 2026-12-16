from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Rifa – administración"
admin.site.site_title = "Rifa"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("rifa.urls")),
]
