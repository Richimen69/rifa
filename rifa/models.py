import datetime
import re
import unicodedata

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from . import iconos


def normalizar_nombre(texto):
    """'  José  PÉREZ-gómez ' -> 'jose perez gomez' (sin acentos, minúsculas, un espacio)."""
    t = unicodedata.normalize("NFD", str(texto or ""))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    return " ".join(re.sub(r"[^a-z0-9ñ]+", " ", t.replace("ñ", "n")).split())


def validar_icono(valor):
    if iconos.normalizar(valor) is None:
        raise ValidationError(
            "Ícono desconocido. Escribe un emoji del catálogo (📺), su nombre (television) o un ícono ti-…"
        )


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    icono = models.CharField(
        max_length=60, default="fe:wrapped-gift", validators=[validar_icono],
        help_text="Emoji del catálogo (📺), su nombre (television) o un ícono de línea ti-…. Ver /panel/iconos/",
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        self.icono = iconos.normalizar(self.icono) or self.icono
        super().save(*args, **kwargs)


class Empleado(models.Model):
    nombre = models.CharField(max_length=150)
    nombre_norm = models.CharField(max_length=160, db_index=True, editable=False, default="")
    # Día y mes de nacimiento (opcionales; ya no se usan para entrar).
    dia = models.PositiveSmallIntegerField("día", null=True, validators=[MinValueValidator(1), MaxValueValidator(31)])
    mes = models.PositiveSmallIntegerField(null=True, validators=[MinValueValidator(1), MaxValueValidator(12)])
    numero_empleado = models.CharField(max_length=30, blank=True)
    participo_en = models.DateTimeField(null=True, blank=True, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["nombre", "dia", "mes"], name="empleado_nombre_cumple_unico")]
        indexes = [models.Index(fields=["mes", "dia"], name="empleado_cumple_idx")]

    def __str__(self):
        return f"{self.nombre} ({self.cumple or 'sin fecha'})"

    @property
    def cumple(self):
        return f"{self.dia:02d}-{self.mes:02d}" if self.dia and self.mes else ""

    def save(self, *args, **kwargs):
        self.nombre = " ".join(self.nombre.split())
        self.nombre_norm = normalizar_nombre(self.nombre)
        super().save(*args, **kwargs)

    def clean(self):
        if self.dia and self.mes:
            try:
                datetime.date(2000, self.mes, self.dia)  # 2000 es bisiesto: acepta 29-02
            except ValueError:
                raise ValidationError({"dia": "Ese día no existe en ese mes."})

    @property
    def nombre_corto(self):
        partes = self.nombre.split()
        if len(partes) >= 2:
            return f"{partes[0]} {partes[1][0]}."
        return self.nombre


class Premio(models.Model):
    REGALO = "regalo"
    BOLETO = "boleto"
    TIPOS = [(REGALO, "Regalo"), (BOLETO, "Boleto sorteo final")]

    tipo = models.CharField(max_length=10, choices=TIPOS, default=REGALO, db_index=True)
    nombre = models.CharField(max_length=120)
    icono = models.CharField(
        max_length=60, default="fe:wrapped-gift", validators=[validar_icono],
        help_text="Emoji del catálogo (📺), su nombre (television) o un ícono de línea ti-…. Ver /panel/iconos/",
    )
    categoria = models.ForeignKey(Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="premios")
    premium = models.BooleanField(default=False, help_text="Se resalta en dorado en el carrusel")
    # OneToOne = la base de datos garantiza que un empleado no tenga 2 premios.
    empleado = models.OneToOneField(
        Empleado, null=True, blank=True, on_delete=models.PROTECT, related_name="premio"
    )
    folio = models.CharField(max_length=20, unique=True, null=True, blank=True)
    asignado_en = models.DateTimeField(null=True, blank=True)
    entregado = models.BooleanField(default=False)
    entregado_en = models.DateTimeField("entregado el", null=True, blank=True)

    class Meta:
        ordering = ["tipo", "categoria__orden", "nombre", "id"]

    def __str__(self):
        return f"{self.nombre} #{self.pk}"

    def save(self, *args, **kwargs):
        self.icono = iconos.normalizar(self.icono) or self.icono
        super().save(*args, **kwargs)

    @property
    def es_boleto(self):
        return self.tipo == self.BOLETO


class IntentoFallido(models.Model):
    ip = models.GenericIPAddressField(db_index=True)
    creado = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name_plural = "intentos fallidos"


class GanadorSorteoFinal(models.Model):
    boleto = models.OneToOneField(Premio, on_delete=models.PROTECT, related_name="ganador_final")
    descripcion = models.CharField("Qué ganó", max_length=200)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado"]
        verbose_name = "ganador del sorteo final"
        verbose_name_plural = "ganadores del sorteo final"

    def __str__(self):
        return f"{self.boleto.empleado} – {self.descripcion}"
