import csv
import json
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from . import importar, services
from .models import Empleado, GanadorSorteoFinal, Premio


def _ip(request):
    if services.cfg("CONFIAR_X_FORWARDED_FOR"):
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if xff:
            return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


@ensure_csrf_cookie
def index(request):
    abierta, inicio, fin = services.estado_ventana()
    return render(
        request,
        "rifa/index.html",
        {
            "cfg": settings.RIFA,
            "abierta": abierta,
            "inicio": inicio,
            "fin": fin,
            "antes_de_inicio": bool(inicio and timezone.now() < inicio),
        },
    )


@require_POST
def api_participar(request):
    ip = _ip(request)
    try:
        if services.demasiados_intentos(ip):
            raise services.RifaError(
                "bloqueado", "Demasiados intentos fallidos. Espera unos minutos e inténtalo de nuevo.", 429
            )
        abierta, inicio, fin = services.estado_ventana()
        if not abierta:
            raise services.RifaError("cerrada", "La rifa no está abierta en este momento.", 403)
        try:
            body = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            raise services.RifaError("json", "Solicitud inválida.")
        nss = re.sub(r"\D", "", str(body.get("nss", "")))
        num = str(body.get("numero_empleado", ""))[:30]
        if len(nss) != 11:
            raise services.RifaError("nss_formato", "El NSS debe tener 11 dígitos.")
        try:
            premio, ya = services.participar(nss, num, ip)
        except services.RifaError as e:
            if e.codigo in ("no_registrado", "datos_invalidos"):
                services.registrar_fallo(ip)
            raise
        return JsonResponse(services.serializar(premio, ya))
    except services.RifaError as e:
        return JsonResponse({"error": e.codigo, "mensaje": e.mensaje}, status=e.status)


@require_GET
def api_estado(request):
    total = Empleado.objects.count()
    participaron = Empleado.objects.filter(participo_en__isnull=False)
    ultimos = [e.nombre_corto for e in participaron.order_by("-participo_en")[:6]]
    return JsonResponse({"total": total, "participaron": participaron.count(), "ultimos": ultimos})


@staff_member_required
def panel(request):
    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "sortear":
            descripcion = request.POST.get("descripcion", "").strip()
            if not descripcion:
                messages.error(request, "Escribe qué se va a sortear.")
            else:
                try:
                    g = services.sortear_final(descripcion)
                    messages.success(request, f"Ganador: {g.boleto.empleado.nombre} ({g.boleto.folio}) – {descripcion}")
                except services.RifaError as e:
                    messages.error(request, e.mensaje)
        elif accion in ("empleados", "regalos"):
            archivo = request.FILES.get("archivo")
            if not archivo:
                messages.error(request, "Elige un archivo CSV.")
            elif archivo.size > 5 * 1024 * 1024:
                messages.error(request, "El archivo pesa más de 5 MB.")
            else:
                texto = importar.leer_texto(archivo.read())
                if accion == "empleados":
                    r = importar.importar_empleados(texto, actualizar=bool(request.POST.get("actualizar")))
                    messages.success(
                        request,
                        f"Empleados: {r['creados']} nuevos, {r['actualizados']} actualizados, {r['existian']} ya existían.",
                    )
                else:
                    r = importar.importar_premios(texto)
                    messages.success(request, f"Se agregaron {r['creados']} regalos.")
                for e in r["errores"][:15]:
                    messages.warning(request, e)
                if len(r["errores"]) > 15:
                    messages.warning(request, f"…y {len(r['errores']) - 15} errores más.")
        elif accion == "reiniciar":
            if request.POST.get("confirmacion", "").strip() != "REINICIAR":
                messages.error(request, "Escribe REINICIAR para confirmar.")
            else:
                n = services.reiniciar_rifa()
                messages.success(request, f"Rifa reiniciada: se liberaron {n} regalos.")
        return redirect("rifa:panel")

    premios = Premio.objects.aggregate(
        regalos=Count("id", filter=Q(tipo=Premio.REGALO)),
        regalos_libres=Count("id", filter=Q(tipo=Premio.REGALO, empleado__isnull=True)),
        boletos=Count("id", filter=Q(tipo=Premio.BOLETO)),
        boletos_libres=Count("id", filter=Q(tipo=Premio.BOLETO, empleado__isnull=True)),
        entregados=Count("id", filter=Q(entregado=True)),
    )
    total_emp = Empleado.objects.count()
    participaron = Empleado.objects.filter(participo_en__isnull=False).count()
    sin_premio_disponible = (total_emp - participaron) - (premios["regalos_libres"] + premios["boletos_libres"])
    asignados = (
        Premio.objects.filter(empleado__isnull=False)
        .select_related("empleado", "categoria")
        .order_by("-asignado_en")
    )
    abierta, inicio, fin = services.estado_ventana()
    return render(
        request,
        "rifa/panel.html",
        {
            "p": premios,
            "total_emp": total_emp,
            "participaron": participaron,
            "faltan_premios": max(sin_premio_disponible, 0),
            "inv": importar.resumen_inventario(),
            "asignados": asignados,
            "ganadores": GanadorSorteoFinal.objects.select_related("boleto__empleado"),
            "abierta": abierta,
            "inicio": inicio,
            "fin": fin,
        },
    )


@staff_member_required
def exportar_csv(request):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="rifa_resultados.csv"'
    resp.write("﻿")  # BOM para que Excel respete acentos
    w = csv.writer(resp)
    w.writerow(["NSS", "Nombre", "Número de empleado", "Participó", "Tipo", "Premio", "Categoría", "Folio", "Entregado", "IP"])
    for e in Empleado.objects.select_related("premio__categoria").order_by("nombre"):
        p = getattr(e, "premio", None)
        w.writerow(
            [
                e.nss,
                e.nombre,
                e.numero_empleado,
                timezone.localtime(e.participo_en).strftime("%d/%m/%Y %H:%M") if e.participo_en else "",
                p.get_tipo_display() if p else "",
                p.nombre if p else "",
                p.categoria.nombre if p and p.categoria else "",
                p.folio if p else "",
                "Sí" if p and p.entregado else "",
                e.ip or "",
            ]
        )
    return resp


PLANTILLAS = {
    "empleados": "nss,nombre,numero_empleado\n12345678901,Ana López Ruiz,1001\n23456789012,Carlos Ruiz Mena,1002\n",
    "regalos": (
        "nombre,categoria,cantidad,premium,icono,categoria_icono\n"
        "Pantalla 50'',Tecnología,2,si,ti-device-tv,ti-cpu\n"
        "Audífonos,Tecnología,5,,ti-headphones,ti-cpu\n"
        "Cafetera,Hogar,4,,ti-coffee,ti-home\n"
        "Freidora de aire,Hogar,1,si,ti-flame,ti-home\n"
        "Termo,Estilo de vida,10,,ti-cup,ti-sparkles\n"
    ),
}


@staff_member_required
def plantilla_csv(request, tipo):
    if tipo not in PLANTILLAS:
        return HttpResponse(status=404)
    resp = HttpResponse("\ufeff" + PLANTILLAS[tipo], content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="plantilla_{tipo}.csv"'
    return resp
