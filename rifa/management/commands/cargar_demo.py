from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from rifa.models import Categoria, Empleado, GanadorSorteoFinal, IntentoFallido, Premio

EMPLEADOS = [
    ("12345678901", "Ana López Ruiz", "1001"),
    ("23456789012", "Carlos Ruiz Mena", "1002"),
    ("34567890123", "María García Soto", "1003"),
    ("45678901234", "Jorge Pérez Luna", "1004"),
    ("56789012345", "Lucía Torres Vega", "1005"),
    ("67890123456", "Pedro Sánchez Gil", "1006"),
    ("78901234567", "Sofía Ramírez Paz", "1007"),
    ("89012345678", "Diego Castro Rey", "1008"),
    ("90123456789", "Elena Morales Cruz", "1009"),
    ("11223344556", "Raúl Herrera Díaz", "1010"),
    ("22334455667", "Paola Navarro Ríos", "1011"),
    ("33445566778", "Iván Flores Mora", "1012"),
]

PREMIOS = [
    ("Pantalla 50''", "Tecnología", "ti-device-tv", True),
    ("Smartwatch", "Tecnología", "ti-device-watch", True),
    ("Audífonos", "Tecnología", "ti-headphones", False),
    ("Bocina bluetooth", "Tecnología", "ti-speakerphone", False),
    ("Freidora de aire", "Hogar", "ti-flame", True),
    ("Cafetera", "Hogar", "ti-coffee", False),
    ("Licuadora", "Hogar", "ti-blender", False),
    ("Bicicleta", "Estilo de vida", "ti-bike", True),
    ("Mochila", "Estilo de vida", "ti-backpack", False),
    ("Termo", "Estilo de vida", "ti-cup", False),
    ("Bocina portátil", "Tecnología", "ti-speakerphone", False),
    ("Set de sartenes", "Hogar", "ti-tools-kitchen-2", False),
]
CATS = {"Tecnología": ("ti-cpu", 1), "Hogar": ("ti-home", 2), "Estilo de vida": ("ti-sparkles", 3)}


class Command(BaseCommand):
    help = "Carga datos de prueba: 12 empleados y 12 regalos. Borra lo que haya con --forzar."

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
        Empleado.objects.bulk_create([Empleado(nss=a, nombre=b, numero_empleado=c) for a, b, c in EMPLEADOS])
        Premio.objects.bulk_create(
            [Premio(nombre=n, categoria=cats[c], icono=i, premium=p) for n, c, i, p in PREMIOS]
        )
        call_command("verificar_premios")
        self.stdout.write(self.style.SUCCESS("Demo lista. NSS de prueba: " + ", ".join(e[0] for e in EMPLEADOS[:4])))
