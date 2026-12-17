from django.contrib import admin, messages
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils import timezone

from . import services


def vista_icono(valor, tam=28):
    if valor and valor.startswith("fe:"):
        return format_html('<img src="{}" width="{}" height="{}" alt="">', static(f"rifa/emoji/{valor[3:]}.svg"), tam, tam)
    return valor or ""

from .models import Categoria, Empleado, GanadorSorteoFinal, IntentoFallido, Premio


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "vista", "icono", "orden")

    @admin.display(description="")
    def vista(self, obj):
        return vista_icono(obj.icono)
    list_editable = ("orden",)


class PremioInline(admin.StackedInline):
    model = Premio
    fk_name = "empleado"
    extra = 0
    can_delete = False
    readonly_fields = ("tipo", "nombre", "categoria", "folio", "asignado_en")
    fields = readonly_fields + ("entregado",)

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "nacimiento", "numero_empleado", "participo_en", "premio_asignado")
    search_fields = ("nombre", "numero_empleado")
    list_filter = ("mes", ("participo_en", admin.EmptyFieldListFilter))
    readonly_fields = ("participo_en", "ip")
    inlines = [PremioInline]
    actions = ["anular"]

    @admin.display(description="Nacimiento (dd-mm)", ordering="mes")
    def nacimiento(self, obj):
        return obj.cumple

    @admin.display(description="Premio")
    def premio_asignado(self, obj):
        p = getattr(obj, "premio", None)
        return f"{p.nombre} ({p.folio})" if p else "—"

    @admin.action(description="Anular participación (libera su premio)")
    def anular(self, request, queryset):
        ok = 0
        for emp in queryset:
            try:
                services.anular_participacion(emp)
                ok += 1
            except services.RifaError as e:
                self.message_user(request, e.mensaje, messages.ERROR)
        if ok:
            self.message_user(request, f"Se anularon {ok} participaciones. Esos empleados pueden volver a participar.")


@admin.register(Premio)
class PremioAdmin(admin.ModelAdmin):
    list_display = ("vista", "nombre", "tipo", "categoria", "premium", "empleado", "folio", "asignado_en", "entregado", "entregado_en")
    list_display_links = ("vista", "nombre")

    @admin.display(description="")
    def vista(self, obj):
        return vista_icono(obj.icono)
    list_filter = ("tipo", "categoria", "premium", "entregado", ("empleado", admin.EmptyFieldListFilter))
    search_fields = ("nombre", "folio", "empleado__nombre")
    readonly_fields = ("empleado", "folio", "asignado_en", "entregado_en")
    list_select_related = ("categoria", "empleado")
    actions = ["marcar_entregado"]

    @admin.action(description="Marcar como entregado")
    def marcar_entregado(self, request, queryset):
        n = queryset.filter(empleado__isnull=False, entregado=False).update(entregado=True, entregado_en=timezone.now())
        self.message_user(request, f"{n} premios marcados como entregados.")


@admin.register(GanadorSorteoFinal)
class GanadorAdmin(admin.ModelAdmin):
    list_display = ("boleto", "empleado", "descripcion", "creado")
    readonly_fields = ("boleto", "creado")

    @admin.display(description="Empleado")
    def empleado(self, obj):
        return obj.boleto.empleado

    def has_add_permission(self, request):
        return False  # se sortea desde /panel/


@admin.register(IntentoFallido)
class IntentoFallidoAdmin(admin.ModelAdmin):
    list_display = ("ip", "creado")
    list_filter = ("creado",)
