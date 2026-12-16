from django.core.management.base import BaseCommand, CommandError

from rifa.importar import importar_premios, leer_texto


class Command(BaseCommand):
    help = (
        "Carga regalos desde un CSV con columnas: nombre,categoria,cantidad,premium,icono,categoria_icono. "
        "Solo 'nombre' es obligatoria; cantidad=1 por defecto."
    )

    def add_arguments(self, parser):
        parser.add_argument("archivo")

    def handle(self, archivo, **opts):
        try:
            with open(archivo, "rb") as f:
                texto = leer_texto(f.read())
        except OSError as e:
            raise CommandError(f"No pude abrir {archivo}: {e}")
        r = importar_premios(texto)
        for e in r["errores"]:
            self.stderr.write(self.style.WARNING(e))
        self.stdout.write(self.style.SUCCESS(f"Regalos creados: {r['creados']}"))
        self.stdout.write("Siguiente paso: python manage.py verificar_premios")
