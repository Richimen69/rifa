"""Lógica de la rifa. Todo lo que decide quién gana qué vive aquí, en el servidor."""
import re
import secrets
from difflib import SequenceMatcher
from datetime import date, datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Categoria, Empleado, normalizar_nombre, GanadorSorteoFinal, IntentoFallido, Premio

ALFABETO_FOLIO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I


class RifaError(Exception):
    def __init__(self, codigo, mensaje, status=400):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.status = status


def cfg(clave):
    return settings.RIFA[clave]


def _fecha(valor):
    if not valor:
        return None
    dt = datetime.fromisoformat(valor)
    return timezone.make_aware(dt) if timezone.is_naive(dt) else dt


def estado_ventana():
    """Devuelve (abierta, inicio, fin)."""
    ahora = timezone.now()
    inicio, fin = _fecha(cfg("INICIO")), _fecha(cfg("FIN"))
    abierta = (inicio is None or ahora >= inicio) and (fin is None or ahora <= fin)
    return abierta, inicio, fin


def demasiados_intentos(ip):
    if not ip:
        return False
    desde = timezone.now() - timedelta(minutes=cfg("VENTANA_MINUTOS"))
    return IntentoFallido.objects.filter(ip=ip, creado__gte=desde).count() >= cfg("MAX_INTENTOS_FALLIDOS")


def registrar_fallo(ip):
    if ip:
        IntentoFallido.objects.create(ip=ip)


def _nuevo_folio():
    prefijo = cfg("PREFIJO_FOLIO")
    while True:
        folio = f"{prefijo}-" + "".join(secrets.choice(ALFABETO_FOLIO) for _ in range(6))
        if not Premio.objects.filter(folio=folio).exists():
            return folio


class ElegirEmpleado(RifaError):
    """Hay varias coincidencias (o solo parecidas): el navegador debe preguntar cuál es."""

    def __init__(self, opciones, titulo="Hay varias personas con ese nombre"):
        super().__init__("elegir", titulo, 200)
        self.opciones = opciones
        self.titulo = titulo


def parse_fecha(texto):
    """Convierte 'dd-mm-aa' (también dd/mm/aaaa, aaaa-mm-dd o número de serie de Excel) a date.

    Año de 2 dígitos: si es mayor que el año actual (aa) se toma como 19aa; si no, 20aa.
    Devuelve None si no es una fecha válida.
    """
    t = str(texto or "").strip()
    if not t:
        return None
    if re.fullmatch(r"\d{5}", t):  # Excel guardó la fecha como número de serie
        try:
            return date(1899, 12, 30) + timedelta(days=int(t))
        except OverflowError:
            return None
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if m:
        a, mes, d = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})", t) or re.fullmatch(r"(\d{2})(\d{2})(\d{2})", t)
        if not m:
            return None
        d, mes, a = (int(x) for x in m.groups())
        if a < 100:
            a += 1900 if a > timezone.localdate().year % 100 else 2000
    try:
        return date(a, mes, d)
    except ValueError:
        return None


def parse_dia_mes(texto):
    """Convierte 'dd-mm' (o dd/mm, ddmm, o una fecha completa) a (dia, mes). None si no es válida."""
    t = str(texto or "").strip()
    m = re.fullmatch(r"(\d{1,2})\s*[-/. ]\s*(\d{1,2})", t) or re.fullmatch(r"(\d{2})(\d{2})", t)
    if m:
        d, mes = (int(x) for x in m.groups())
    else:
        f = parse_fecha(t)  # también acepta fechas completas y números de serie de Excel
        if f is None:
            return None
        d, mes = f.day, f.month
    try:
        date(2000, mes, d)  # 2000 es bisiesto: acepta 29-02
    except ValueError:
        return None
    return d, mes


def _norm(x):
    return (x or "").strip().lower()


def buscar_empleados(texto):
    """Busca por nombre completo. Devuelve (candidatos, modo).

    modo = "exacto"   el nombre coincide completo (sin importar acentos/mayúsculas)
           "parcial"  todas las palabras escritas están en el nombre ("ana lopez" → "Ana López Ruiz")
           "parecido" no hay coincidencia, pero hay nombres muy parecidos (errores de dedo)
    """
    n = normalizar_nombre(texto)
    exactos = list(Empleado.objects.filter(nombre_norm=n).order_by("nombre"))
    if exactos:
        return exactos, "exacto"
    qs = Empleado.objects.all()
    for palabra in n.split():
        qs = qs.filter(nombre_norm__regex=r"(^| )" + re.escape(palabra) + r"( |$)")
    parcial = list(qs.order_by("nombre")[:8])
    if parcial:
        return parcial, "parcial"
    puntuados = []
    for e in Empleado.objects.only("id", "nombre", "nombre_norm", "numero_empleado"):
        r = max(
            SequenceMatcher(None, n, e.nombre_norm).ratio(),
            SequenceMatcher(None, n, " ".join(e.nombre_norm.split()[: len(n.split())])).ratio(),
        )
        if r >= 0.8:
            puntuados.append((r, e.nombre, e))
    puntuados.sort(key=lambda x: (-x[0], x[1]))
    return [e for _, _, e in puntuados[:4]], "parecido"


def _opciones(candidatos):
    repetidos = {e.nombre_norm for e in candidatos if sum(1 for o in candidatos if o.nombre_norm == e.nombre_norm) > 1}
    salida = []
    for e in candidatos:
        etiqueta = e.nombre
        if e.nombre_norm in repetidos:
            extra = f"núm. {e.numero_empleado}" if e.numero_empleado else (f"cumple {e.cumple}" if e.cumple else f"#{e.pk}")
            etiqueta = f"{e.nombre} ({extra})"
        salida.append({"id": e.pk, "nombre": etiqueta})
    return salida


def participar(nombre, numero_empleado="", ip=None, empleado_id=None):
    """Asigna un premio al empleado de forma atómica.

    El empleado se identifica por su nombre completo (y, si está activado, su
    número de empleado). Si hay varias coincidencias o solo nombres parecidos,
    se lanza ElegirEmpleado y el navegador vuelve a llamar con empleado_id.

    Devuelve (premio, ya_participo). Es seguro aunque cientos de personas
    entren al mismo tiempo (requiere Postgres):
      * El empleado se bloquea con SELECT ... FOR UPDATE: doble clic o dos
        pestañas esperan y luego ven el premio ya asignado.
      * El premio se toma con FOR UPDATE SKIP LOCKED: dos empleados
        simultáneos nunca reciben el mismo premio.
      * Premio.empleado es OneToOne: la base de datos rechaza duplicados.
    """
    if len(normalizar_nombre(nombre).split()) < 2:
        raise RifaError("nombre_corto", "Escribe tu nombre y al menos un apellido.")

    candidatos, modo = buscar_empleados(nombre)
    if not candidatos:
        raise RifaError(
            "no_registrado", "No encontramos ese nombre en la rifa. Escríbelo como aparece en tu nómina.", 404
        )

    if cfg("REQUIERE_NUM_EMPLEADO"):
        num = _norm(numero_empleado)
        candidatos = [e for e in candidatos if _norm(e.numero_empleado) and _norm(e.numero_empleado) == num]
        if not candidatos:
            raise RifaError("datos_invalidos", "El nombre y el número de empleado no coinciden.", 403)

    if len(candidatos) > 1 or modo == "parecido":
        if empleado_id in (None, ""):
            if modo == "parecido":
                titulo = "¿Eres tú?" if len(candidatos) == 1 else "¿Eres alguna de estas personas?"
            else:
                titulo = "Hay varias personas con ese nombre"
            raise ElegirEmpleado(_opciones(candidatos), titulo)
        try:
            empleado_id = int(empleado_id)
        except (TypeError, ValueError):
            empleado_id = None
        candidatos = [e for e in candidatos if e.pk == empleado_id]
        if not candidatos:
            raise RifaError("datos_invalidos", "Esa persona no coincide con el nombre que escribiste.", 403)

    with transaction.atomic():
        emp = Empleado.objects.select_for_update().get(pk=candidatos[0].pk)

        existente = Premio.objects.filter(empleado=emp).first()
        if existente:
            return existente, True

        premio = (
            Premio.objects.select_for_update(skip_locked=True)
            .filter(empleado__isnull=True)
            .order_by("?")
            .first()
        )
        if premio is None:
            raise RifaError("sin_premios", "Ya no quedan premios disponibles. Avisa a Recursos Humanos.", 409)

        ahora = timezone.now()
        premio.empleado = emp
        premio.asignado_en = ahora
        premio.folio = _nuevo_folio()
        premio.save(update_fields=["empleado", "asignado_en", "folio"])

        emp.participo_en = ahora
        emp.ip = ip
        emp.save(update_fields=["participo_en", "ip"])

    return premio, False


def carrusel_para(premio):
    """Lista de regalos (sin repetir) que se muestran girando en el carrusel."""
    qs = Premio.objects.filter(tipo=Premio.REGALO)
    if premio.categoria_id:
        qs = qs.filter(categoria_id=premio.categoria_id)
    vistos, items = set(), []
    for nombre, icono, premium in qs.values_list("nombre", "icono", "premium").order_by("nombre"):
        if nombre not in vistos:
            vistos.add(nombre)
            items.append({"nombre": nombre, "icono": icono, "premium": premium})
    return items


def serializar(premio, ya_participo):
    emp = premio.empleado
    data = {
        "nombre": emp.nombre,
        "ya_participo": ya_participo,
        "tipo": premio.tipo,
        "folio": premio.folio,
        "fecha": timezone.localtime(premio.asignado_en).strftime("%d/%m/%Y %H:%M"),
        "premio": {"nombre": premio.nombre, "icono": premio.icono, "premium": premio.premium},
        "categoria": None,
        "carrusel": [],
        # Para el raspadito de "3 iguales": las otras categorías salen como distractores.
        "categorias": [{"nombre": c.nombre, "icono": c.icono} for c in Categoria.objects.all()],
        "texto": cfg("TEXTO_BOLETO") if premio.es_boleto else cfg("TEXTO_ENTREGA"),
    }
    if not premio.es_boleto:
        if premio.categoria:
            data["categoria"] = {"nombre": premio.categoria.nombre, "icono": premio.categoria.icono}
        data["carrusel"] = carrusel_para(premio)
    return data


def anular_participacion(empleado):
    """Libera el premio de un empleado (p. ej. si alguien entró con su fecha)."""
    with transaction.atomic():
        emp = Empleado.objects.select_for_update().get(pk=empleado.pk)
        premio = Premio.objects.select_for_update(of=("self",)).filter(empleado=emp).order_by().first()
        if premio:
            if GanadorSorteoFinal.objects.filter(boleto=premio).exists():
                raise RifaError("ganador_final", f"{emp.nombre} ya ganó el sorteo final; elimina ese registro primero.")
            premio.empleado = None
            premio.folio = None
            premio.asignado_en = None
            premio.entregado = False
            premio.entregado_en = None
            premio.save(update_fields=["empleado", "folio", "asignado_en", "entregado", "entregado_en"])
        emp.participo_en = None
        emp.ip = None
        emp.save(update_fields=["participo_en", "ip"])


def sortear_final(descripcion):
    """Elige al azar un boleto asignado que aún no haya ganado el sorteo final."""
    with transaction.atomic():
        boleto = (
            Premio.objects.select_for_update(skip_locked=True, of=("self",))
            .filter(tipo=Premio.BOLETO, empleado__isnull=False, ganador_final__isnull=True)
            .order_by("?")
            .first()
        )
        if boleto is None:
            raise RifaError("sin_boletos", "No hay boletos participando (o todos ya ganaron).")
        return GanadorSorteoFinal.objects.create(boleto=boleto, descripcion=descripcion)


def reiniciar_rifa():
    """Libera todos los premios. Conserva empleados, regalos y categorías."""
    with transaction.atomic():
        GanadorSorteoFinal.objects.all().delete()
        n = Premio.objects.filter(empleado__isnull=False).update(
            empleado=None, folio=None, asignado_en=None, entregado=False, entregado_en=None
        )
        Empleado.objects.update(participo_en=None, ip=None)
        IntentoFallido.objects.all().delete()
    return n


def marcar_entrega(premio_id, entregado=True):
    """Marca (o desmarca) un premio asignado como entregado. Devuelve el premio."""
    with transaction.atomic():
        premio = (
            Premio.objects.select_for_update(of=("self",))
            .select_related("empleado")
            .filter(pk=premio_id, empleado__isnull=False)
            .first()
        )
        if premio is None:
            raise RifaError("no_existe", "Ese premio no está asignado a nadie.")
        premio.entregado = entregado
        premio.entregado_en = timezone.now() if entregado else None
        premio.save(update_fields=["entregado", "entregado_en"])
    return premio
