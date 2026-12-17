from django.urls import path

from . import views

app_name = "rifa"

urlpatterns = [
    path("", views.index, name="index"),
    path("api/participar/", views.api_participar, name="api_participar"),
    path("api/estado/", views.api_estado, name="api_estado"),
    path("panel/", views.panel, name="panel"),
    path("panel/iconos/", views.catalogo_iconos, name="iconos"),
    path("panel/exportar.csv", views.exportar_csv, name="exportar"),
    path("panel/plantilla-<str:tipo>.csv", views.plantilla_csv, name="plantilla"),
]
