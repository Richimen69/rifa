"""Lógica de la rifa. Todo lo que decide quién gana qué vive aquí, en el servidor."""
import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Categoria, Empleado, GanadorSorteoFinal, IntentoFallido, Premio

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


def participar(nss, numero_empleado="", ip=None):
    """Asigna un premio al empleado de forma atómica.

    Devuelve (premio, ya_participo). Es seguro aunque cientos de personas
    entren al mismo tiempo (requiere Postgres):
      * El empleado se bloquea con SELECT ... FOR UPDATE: doble clic o dos
        pestañas esperan y luego ven el premio ya asignado.
      * El premio se toma con FOR UPDATE SKIP LOCKED: dos empleados
        simultáneos nunca reciben el mismo premio.
      * Premio.empleado es OneToOne: la base de datos rechaza duplicados.
    """
    with transaction.atomic():
        try:
            emp = Empleado.objects.select_for_update().get(nss=nss)
        except Empleado.DoesNotExist:
            raise RifaError("no_registrado", "Ese NSS no está registrado en la rifa.", 404)

        if cfg("REQUIERE_NUM_EMPLEADO"):
            esperado = (emp.numero_empleado or "").strip().lower()
            if not esperado or esperado != (numero_empleado or "").strip().lower():
                raise RifaError("datos_invalidos", "El NSS y el número de empleado no coinciden.", 403)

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
    """Libera el premio de un empleado (p. ej. si alguien usó su NSS)."""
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
            premio.save(update_fields=["empleado", "folio", "asignado_en", "entregado"])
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
            empleado=None, folio=None, asignado_en=None, entregado=False
        )
        Empleado.objects.update(participo_en=None, ip=None)
        IntentoFallido.objects.all().delete()
    return n
