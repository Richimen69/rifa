"""Carga de empleados y regalos desde CSV. Lo usan los comandos y el panel."""
import csv
import io
import re

from django.db import transaction

from .models import Categoria, Empleado, Premio
from . import iconos
from .services import parse_dia_mes

SI = {"1", "si", "sí", "true", "x", "yes"}


def leer_texto(archivo_bytes):
    """Excel guarda a veces en UTF-8 y a veces en Windows-1252: probamos ambos."""
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return archivo_bytes.decode(cod)
        except UnicodeDecodeError:
            continue
    return archivo_bytes.decode("latin-1")


def _filas(texto):
    muestra = texto[:2048]
    try:
        dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t")
    except csv.Error:
        dialecto = csv.excel
    for i, fila in enumerate(csv.DictReader(io.StringIO(texto), dialect=dialecto), start=2):
        yield i, {(k or "").strip().lower().replace("ú", "u").replace("í", "i"): (v or "").strip() for k, v in fila.items()}


@transaction.atomic
def importar_empleados(texto, actualizar=False):
    res = {"creados": 0, "actualizados": 0, "existian": 0, "errores": []}
    for i, fila in _filas(texto):
        nombre = " ".join(fila.get("nombre", "").split())
        crudo = (
            fila.get("fecha_nacimiento", "") or fila.get("fecha", "") or fila.get("nacimiento", "")
            or fila.get("cumpleanos", "") or fila.get("cumple", "")
        )
        dm = parse_dia_mes(crudo)
        num = fila.get("numero_empleado", "") or fila.get("numero", "")
        if not nombre:
            res["errores"].append(f"Línea {i}: falta el nombre")
            continue
        if dm is None:
            res["errores"].append(f"Línea {i}: fecha «{crudo}» inválida para {nombre} (usa dd-mm)")
            continue
        obj, creado = Empleado.objects.get_or_create(
            nombre=nombre, dia=dm[0], mes=dm[1], defaults={"numero_empleado": num}
        )
        if creado:
            res["creados"] += 1
        elif actualizar:
            obj.numero_empleado = num
            obj.save(update_fields=["numero_empleado"])
            res["actualizados"] += 1
        else:
            res["existian"] += 1
    return res


@transaction.atomic
def importar_premios(texto):
    res = {"creados": 0, "errores": []}
    for i, fila in _filas(texto):
        nombre = fila.get("nombre")
        if not nombre:
            res["errores"].append(f"Línea {i}: sin nombre")
            continue
        cat = None
        if fila.get("categoria"):
            cat, _ = Categoria.objects.get_or_create(nombre=fila["categoria"])
            if fila.get("categoria_icono"):
                ci = iconos.normalizar(fila["categoria_icono"])
                if ci is None:
                    res["errores"].append(f"Línea {i}: ícono de categoría «{fila['categoria_icono']}» desconocido; se dejó el anterior")
                elif cat.icono != ci:
                    cat.icono = ci
                    cat.save(update_fields=["icono"])
        try:
            cantidad = int(fila.get("cantidad") or 1)
            if cantidad < 1 or cantidad > 1000:
                raise ValueError
        except ValueError:
            res["errores"].append(f"Línea {i}: cantidad inválida «{fila.get('cantidad')}»")
            continue
        icono = iconos.normalizar(fila.get("icono"))
        if icono is None:
            res["errores"].append(f"Línea {i}: ícono «{fila.get('icono')}» desconocido para {nombre}; se usó 🎁")
            icono = "fe:wrapped-gift"
        Premio.objects.bulk_create(
            [
                Premio(
                    tipo=Premio.REGALO,
                    nombre=nombre,
                    categoria=cat,
                    premium=fila.get("premium", "").lower() in SI,
                    icono=icono,
                )
                for _ in range(cantidad)
            ]
        )
        res["creados"] += cantidad
    return res


def resumen_inventario():
    pendientes = Empleado.objects.filter(participo_en__isnull=True).count()
    libres = Premio.objects.filter(tipo=Premio.REGALO, empleado__isnull=True).count()
    return {
        "empleados": Empleado.objects.count(),
        "pendientes": pendientes,
        "regalos": Premio.objects.filter(tipo=Premio.REGALO).count(),
        "libres": libres,
        "faltan": max(pendientes - libres, 0),
    }
