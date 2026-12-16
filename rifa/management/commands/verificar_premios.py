from django.core.management.base import BaseCommand, CommandError

from rifa.models import Empleado, Premio


class Command(BaseCommand):
    help = "Revisa que haya al menos un regalo libre por cada empleado que aún no participa."

    def handle(self, **opts):
        empleados = Empleado.objects.count()
        pendientes = Empleado.objects.filter(participo_en__isnull=True).count()
        regalos = Premio.objects.filter(tipo=Premio.REGALO).count()
        libres = Premio.objects.filter(tipo=Premio.REGALO, empleado__isnull=True).count()
        self.stdout.write(f"Empleados: {empleados} (pendientes: {pendientes})")
        self.stdout.write(f"Regalos:   {regalos} (libres: {libres})")
        if libres < pendientes:
            raise CommandError(
                f"Faltan {pendientes - libres} regalos para que todos reciban uno. "
                "Agrégalos con cargar_premios o desde /admin/."
            )
        sobran = libres - pendientes
        self.stdout.write(self.style.SUCCESS(
            "Todo listo: cada empleado recibirá un regalo." + (f" Sobran {sobran}." if sobran else "")
        ))
