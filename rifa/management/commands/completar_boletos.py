from django.core.management.base import BaseCommand

from rifa.models import Empleado, Premio


class Command(BaseCommand):
    help = "Crea los boletos del sorteo final que faltan para que haya un premio por cada empleado."

    def add_arguments(self, parser):
        parser.add_argument("--nombre", default="Boleto dorado para el sorteo final")
        parser.add_argument("--icono", default="ti-ticket")

    def handle(self, nombre, icono, **opts):
        pendientes = Empleado.objects.filter(participo_en__isnull=True).count()
        libres = Premio.objects.filter(empleado__isnull=True).count()
        faltan = pendientes - libres
        if faltan <= 0:
            self.stdout.write(
                self.style.SUCCESS(
                    f"No faltan boletos: {pendientes} empleados pendientes y {libres} premios libres."
                    + (f" Sobran {-faltan} premios." if faltan < 0 else "")
                )
            )
            return
        Premio.objects.bulk_create([Premio(tipo=Premio.BOLETO, nombre=nombre, icono=icono) for _ in range(faltan)])
        self.stdout.write(self.style.SUCCESS(f"Se crearon {faltan} boletos. Ahora hay un premio por cada empleado."))
