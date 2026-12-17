from django.core.management.base import BaseCommand, CommandError

from rifa.importar import importar_empleados, leer_texto


class Command(BaseCommand):
    help = "Carga empleados desde un CSV con columnas: nombre,fecha_nacimiento,numero_empleado (la última es opcional)."

    def add_arguments(self, parser):
        parser.add_argument("archivo")
        parser.add_argument("--actualizar", action="store_true", help="Actualiza el número de empleado si el nombre y la fecha ya existen")

    def handle(self, archivo, actualizar, **opts):
        try:
            with open(archivo, "rb") as f:
                texto = leer_texto(f.read())
        except OSError as e:
            raise CommandError(f"No pude abrir {archivo}: {e}")
        r = importar_empleados(texto, actualizar)
        for e in r["errores"]:
            self.stderr.write(self.style.WARNING(e))
        self.stdout.write(self.style.SUCCESS(
            f"Empleados creados: {r['creados']}, actualizados: {r['actualizados']}, "
            f"ya existían: {r['existian']}, con error: {len(r['errores'])}"
        ))
