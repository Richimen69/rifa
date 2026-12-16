from django.core.management.base import BaseCommand

from rifa import services


class Command(BaseCommand):
    help = "Libera todos los regalos asignados. Empleados y regalos se conservan; todos pueden volver a participar."

    def add_arguments(self, parser):
        parser.add_argument("--si", action="store_true", help="No pedir confirmación")

    def handle(self, si, **opts):
        if not si:
            r = input("Esto borra TODOS los resultados de la rifa. Escribe REINICIAR para continuar: ")
            if r.strip() != "REINICIAR":
                self.stdout.write("Cancelado.")
                return
        n = services.reiniciar_rifa()
        self.stdout.write(self.style.SUCCESS(f"Listo: se liberaron {n} regalos. Todos pueden volver a participar."))
