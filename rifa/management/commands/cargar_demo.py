from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from rifa.models import Categoria, Empleado, GanadorSorteoFinal, IntentoFallido, Premio

EMPLEADOS = [
    # (nombre completo, número). Hay dos "Ana López" para probar la pantalla de "elige tu nombre".
    ("Ana López Ruiz", "1001"),
    ("Ana López Mena", "1013"),
    ("Carlos Ruiz Mena", "1002"),
    ("María García Soto", "1003"),
    ("Jorge Pérez Luna", "1004"),
    ("Lucía Torres Vega", "1005"),
    ("Pedro Sánchez Gil", "1006"),
    ("Sofía Ramírez Paz", "1007"),
    ("Diego Castro Rey", "1008"),
    ("Elena Morales Cruz", "1009"),
    ("Raúl Herrera Díaz", "1010"),
    ("Paola Navarro Ríos", "1011"),
    ("Iván Flores Mora", "1012"),
]

PREMIOS = [
    ("Pantalla 50''", "Tecnología", "fe:television", True),
    ("Smartwatch", "Tecnología", "fe:watch", True),
    ("Audífonos", "Tecnología", "fe:headphone", False),
    ("Bocina bluetooth", "Tecnología", "fe:speaker-high-volume", False),
    ("Freidora de aire", "Hogar", "fe:fire", True),
    ("Cafetera", "Hogar", "fe:hot-beverage", False),
    ("Licuadora", "Hogar", "fe:bowl-with-spoon", False),
    ("Bicicleta", "Estilo de vida", "fe:bicycle", True),
    ("Mochila", "Estilo de vida", "fe:backpack", False),
    ("Termo", "Estilo de vida", "fe:teacup-without-handle", False),
    ("Bocina portátil", "Tecnología", "fe:radio", False),
    ("Set de sartenes", "Hogar", "fe:cooking", False),
    ("Canasta navideña", "Hogar", "fe:basket", False),
]
CATS = {"Tecnología": ("fe:robot", 1), "Hogar": ("fe:house", 2), "Estilo de vida": ("fe:sparkles", 3)}


class Command(BaseCommand):
    help = "Carga datos de prueba: 13 empleados y 12 regalos. Borra lo que haya con --forzar."

    def add_arguments(self, parser):
        parser.add_argument("--forzar", action="store_true")

    def handle(self, forzar, **opts):
        if Empleado.objects.exists() or Premio.objects.exists():
            if not forzar:
                raise CommandError("Ya hay datos. Usa --forzar para BORRARLOS y cargar la demo.")
            GanadorSorteoFinal.objects.all().delete()
            Premio.objects.all().delete()
            Empleado.objects.all().delete()
            Categoria.objects.all().delete()
            IntentoFallido.objects.all().delete()
        cats = {n: Categoria.objects.create(nombre=n, icono=i, orden=o) for n, (i, o) in CATS.items()}
        for nombre, num in EMPLEADOS:
            Empleado.objects.create(nombre=nombre, numero_empleado=num)
        Premio.objects.bulk_create(
            [Premio(nombre=n, categoria=cats[c], icono=i, premium=p) for n, c, i, p in PREMIOS]
        )
        call_command("verificar_premios")
        self.stdout.write(self.style.SUCCESS("Demo lista. Prueba con: Carlos Ruiz, maria garcia, Jorge Peres (con error) o Ana López (hay dos)."))
