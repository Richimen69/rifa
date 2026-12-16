from django.core.validators import RegexValidator
from django.db import models

nss_validator = RegexValidator(r"^\d{11}$", "El NSS debe tener exactamente 11 dígitos.")


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    icono = models.CharField(
        max_length=60, default="ti-gift", help_text="Clase de Tabler Icons, p. ej. ti-cpu, ti-home, ti-sparkles"
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.nombre


class Empleado(models.Model):
    nss = models.CharField("NSS", max_length=11, unique=True, validators=[nss_validator])
    nombre = models.CharField(max_length=150)
    numero_empleado = models.CharField(max_length=30, blank=True)
    participo_en = models.DateTimeField(null=True, blank=True, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.nss})"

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
    icono = models.CharField(max_length=60, default="ti-gift")
    categoria = models.ForeignKey(Categoria, null=True, blank=True, on_delete=models.PROTECT, related_name="premios")
    premium = models.BooleanField(default=False, help_text="Se resalta en dorado en el carrusel")
    # OneToOne = la base de datos garantiza que un empleado no tenga 2 premios.
    empleado = models.OneToOneField(
        Empleado, null=True, blank=True, on_delete=models.PROTECT, related_name="premio"
    )
    folio = models.CharField(max_length=20, unique=True, null=True, blank=True)
    asignado_en = models.DateTimeField(null=True, blank=True)
    entregado = models.BooleanField(default=False)

    class Meta:
        ordering = ["tipo", "categoria__orden", "nombre", "id"]

    def __str__(self):
        return f"{self.nombre} #{self.pk}"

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
