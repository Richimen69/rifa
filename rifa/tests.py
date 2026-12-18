import json
import threading
from unittest import skipUnless

from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from . import importar, services
from .models import Empleado, Premio, normalizar_nombre

PALABRAS = ["Alfa", "Bravo", "Charlie", "Delta", "Eco", "Foxtrot", "Golf", "Hotel", "India", "Julieta"]


def nom(i):
    """Nombre único y sin parecido fuerte entre sí: 'Bravo Charlie Delta' etc."""
    return f"{PALABRAS[i % 10]} {PALABRAS[(i // 10) % 10]}son Empleado{i}"


def crear(n):
    """n empleados y n regalos: todos reciben."""
    Empleado.objects.bulk_create(
        [Empleado(nombre=nom(i), nombre_norm=normalizar_nombre(nom(i))) for i in range(1, n + 1)]
    )
    Premio.objects.bulk_create([Premio(nombre=f"Regalo {i}") for i in range(n)])


def post(c, **data):
    return c.post("/api/participar/", json.dumps(data), content_type="application/json")


class NombreTests(TestCase):
    def test_normalizar(self):
        self.assertEqual(normalizar_nombre("  José  PÉREZ-gómez "), "jose perez gomez")
        self.assertEqual(normalizar_nombre("Iñaki Núñez"), "inaki nunez")

    def test_busqueda(self):
        for n in ("José Pérez Gómez", "Ana López Ruiz", "Ana López Mena", "Juan Pérez Gómez", "Juan Pérez Gómez"):
            Empleado.objects.create(nombre=n, numero_empleado=str(len(Empleado.objects.all()) + 1))
        c, modo = services.buscar_empleados("jose perez gomez")
        self.assertEqual((len(c), modo), (1, "exacto"))
        c, modo = services.buscar_empleados("Jose Perez")
        self.assertEqual((len(c), modo), (1, "parcial"))
        c, modo = services.buscar_empleados("ana lopez")
        self.assertEqual((len(c), modo), (2, "parcial"))
        c, modo = services.buscar_empleados("Jose Peres Gomes")
        self.assertEqual(modo, "parecido")
        self.assertEqual(c[0].nombre, "José Pérez Gómez")
        c, modo = services.buscar_empleados("Zacarías Inventado")
        self.assertEqual(c, [])
        # Homónimos: las opciones llevan el número para distinguirlos
        with self.assertRaises(services.ElegirEmpleado) as e:
            services.participar("Juan Pérez Gómez")
        self.assertTrue(all("núm." in o["nombre"] for o in e.exception.opciones))


class ParticiparTests(TestCase):
    def setUp(self):
        crear(5)

    def test_un_premio_y_misma_respuesta_al_repetir(self):
        p1, ya1 = services.participar(nom(1))
        p2, ya2 = services.participar(nom(1).upper())
        self.assertFalse(ya1)
        self.assertTrue(ya2)
        self.assertEqual(p1.pk, p2.pk)
        self.assertTrue(p1.folio)

    def test_todos_reciben_distinto_y_luego_se_acaba(self):
        ids = {services.participar(nom(i))[0].pk for i in range(1, 6)}
        self.assertEqual(len(ids), 5)
        Empleado.objects.create(nombre="Persona Extra Final")
        with self.assertRaises(services.RifaError) as e:
            services.participar("Persona Extra Final")
        self.assertEqual(e.exception.codigo, "sin_premios")

    def test_nombre_corto_y_no_registrado(self):
        with self.assertRaises(services.RifaError) as e:
            services.participar("Bravo")
        self.assertEqual(e.exception.codigo, "nombre_corto")
        with self.assertRaises(services.RifaError) as e:
            services.participar("Zacarías Inventado")
        self.assertEqual(e.exception.codigo, "no_registrado")

    def test_parecido_pide_confirmar(self):
        with self.assertRaises(services.ElegirEmpleado) as e:
            services.participar(nom(2).replace("Empleado2", "Empleadp2"))
        opcion = e.exception.opciones[0]
        self.assertEqual(opcion["nombre"], nom(2))
        p, _ = services.participar(nom(2).replace("Empleado2", "Empleadp2"), empleado_id=opcion["id"])
        self.assertEqual(p.empleado.nombre, nom(2))
        with self.assertRaises(services.RifaError):
            services.participar(nom(3).replace("Empleado3", "Empleadp3"), empleado_id=999999)

    def test_api_y_bloqueo_por_intentos(self):
        c = Client()
        r = post(c, nombre=nom(2).lower())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["tipo"], "regalo")
        self.assertEqual(post(c, nombre="Bravo").status_code, 400)
        for _ in range(8):
            post(c, nombre="Zacarías Inventado")
        self.assertEqual(post(c, nombre=nom(3)).status_code, 429)

    def test_api_elegir(self):
        Empleado.objects.create(nombre="Ana López Ruiz")
        Empleado.objects.create(nombre="Ana López Mena")
        Premio.objects.bulk_create([Premio(nombre="x"), Premio(nombre="y")])
        c = Client()
        r = post(c, nombre="ana lopez")
        self.assertEqual(r.status_code, 200)
        self.assertEqual({o["nombre"] for o in r.json()["elegir"]}, {"Ana López Ruiz", "Ana López Mena"})
        self.assertIn("titulo", r.json())
        mena = Empleado.objects.get(nombre="Ana López Mena")
        r = post(c, nombre="ana lopez", empleado_id=mena.pk)
        self.assertEqual(r.json()["nombre"], "Ana López Mena")

    @override_settings(RIFA={**services.settings.RIFA, "REQUIERE_NUM_EMPLEADO": True})
    def test_numero_de_empleado(self):
        Empleado.objects.filter(nombre=nom(5)).update(numero_empleado="A77")
        with self.assertRaises(services.RifaError):
            services.participar(nom(5), "999")
        p, _ = services.participar(nom(5), "a77")
        self.assertTrue(p.folio)

    def test_anular_libera_premio(self):
        p, _ = services.participar(nom(4))
        services.anular_participacion(Empleado.objects.get(nombre=nom(4)))
        p.refresh_from_db()
        self.assertIsNone(p.empleado_id)

    @override_settings(RIFA={**services.settings.RIFA, "INICIO": "2099-01-01T00:00"})
    def test_rifa_cerrada(self):
        self.assertEqual(post(Client(), nombre=nom(1)).status_code, 403)


class EntregaTests(TestCase):
    def setUp(self):
        crear(3)
        from django.contrib.auth.models import User
        User.objects.create_superuser("rh", "rh@x.com", "Clave12345")
        self.c = Client()
        self.c.login(username="rh", password="Clave12345")

    def test_entregar_y_deshacer_desde_panel(self):
        p, _ = services.participar(nom(1))
        r = self.c.get("/panel/", {"q": p.folio.lower()})
        self.assertContains(r, p.folio)
        self.assertNotContains(r, nom(2))
        r = self.c.post("/panel/", {"accion": "entregar", "premio_id": p.pk, "q": p.folio}, follow=True)
        self.assertContains(r, "Entregado:")
        p.refresh_from_db()
        self.assertTrue(p.entregado)
        self.assertIsNotNone(p.entregado_en)
        r = self.c.get("/panel/", {"estado": "pendientes"})
        self.assertNotContains(r, p.folio)
        self.c.post("/panel/", {"accion": "desentregar", "premio_id": p.pk})
        p.refresh_from_db()
        self.assertFalse(p.entregado)

    def test_buscar_sin_acentos_y_no_entregar_libres(self):
        Empleado.objects.create(nombre="Raúl Herrera Díaz")
        Premio.objects.create(nombre="extra")
        p, _ = services.participar("Raul Herrera Diaz")
        r = self.c.get("/panel/", {"q": "raul herrera"})
        self.assertContains(r, p.folio)
        libre = Premio.objects.filter(empleado__isnull=True).first()
        self.c.post("/panel/", {"accion": "entregar", "premio_id": libre.pk})
        libre.refresh_from_db()
        self.assertFalse(libre.entregado)


class IconosTests(TestCase):
    def test_normalizar(self):
        from . import iconos
        self.assertEqual(iconos.normalizar("📺"), "fe:television")
        self.assertEqual(iconos.normalizar("❄️"), "fe:snowflake")  # con selector de variación
        self.assertEqual(iconos.normalizar("Television"), "fe:television")
        self.assertEqual(iconos.normalizar("fe:hot-beverage"), "fe:hot-beverage")
        self.assertEqual(iconos.normalizar("ti-coffee"), "ti-coffee")
        self.assertEqual(iconos.normalizar(""), "fe:wrapped-gift")
        self.assertIsNone(iconos.normalizar("no-existe"))

    def test_todos_los_svg_existen(self):
        import os
        from django.conf import settings
        from . import iconos
        base = os.path.join(settings.BASE_DIR, "rifa", "static", "rifa", "emoji")
        faltan = [n for n in iconos.NOMBRES if not os.path.exists(os.path.join(base, n + ".svg"))]
        self.assertEqual(faltan, [])

    def test_csv_con_emojis(self):
        r = importar.importar_premios("nombre,categoria,icono,categoria_icono\nTele,Tecno,📺,🤖\nRaro,Tecno,xyz,\n")
        self.assertEqual(r["creados"], 2)
        self.assertEqual(len(r["errores"]), 1)
        self.assertEqual(Premio.objects.get(nombre="Tele").icono, "fe:television")
        self.assertEqual(Premio.objects.get(nombre="Raro").icono, "fe:wrapped-gift")
        from .models import Categoria
        self.assertEqual(Categoria.objects.get(nombre="Tecno").icono, "fe:robot")


class ImportarTests(TestCase):
    def test_csv_empleados(self):
        r = importar.importar_empleados(
            "nombre;numero_empleado\n"
            "Ana López Ruiz;1\n"
            "ana lopez  ruiz;\n"
            "Ana López Ruiz;9\n"
            "Solo;3\n"
            "Beto Ruiz;\n"
        )
        # 2.ª fila = misma persona (sin número); 3.ª = homónimo con otro número
        self.assertEqual((r["creados"], r["existian"], len(r["errores"])), (3, 1, 1))
        self.assertEqual(Empleado.objects.filter(nombre_norm="ana lopez ruiz").count(), 2)

    def test_fecha_opcional_pero_valida(self):
        r = importar.importar_empleados("nombre,fecha_nacimiento\nCon Fecha Uno,15-03\nSin Fecha Dos,\nMala Fecha Tres,31-02\n")
        self.assertEqual((r["creados"], len(r["errores"])), (2, 1))
        self.assertEqual(Empleado.objects.get(nombre="Con Fecha Uno").cumple, "15-03")


@skipUnless(connection.vendor == "postgresql", "La prueba de concurrencia requiere Postgres")
class ConcurrenciaTests(TransactionTestCase):
    def test_60_personas_al_mismo_tiempo(self):
        n = 60
        crear(n)
        barrera = threading.Barrier(n)
        resultados, errores = [], []

        def jugar(i):
            try:
                barrera.wait()
                for _ in range(2):  # doble clic
                    p, _ = services.participar(nom(i))
                    resultados.append((i, p.pk))
            except Exception as e:  # pragma: no cover
                errores.append(e)
            finally:
                connections.close_all()

        hilos = [threading.Thread(target=jugar, args=(i,)) for i in range(1, n + 1)]
        [h.start() for h in hilos]
        [h.join() for h in hilos]
        self.assertEqual(errores, [])
        por_empleado = {}
        for i, pk in resultados:
            por_empleado.setdefault(i, set()).add(pk)
        self.assertTrue(all(len(v) == 1 for v in por_empleado.values()), "un empleado recibió 2 premios")
        premios = [next(iter(v)) for v in por_empleado.values()]
        self.assertEqual(len(premios), len(set(premios)), "un premio se repitió")
        self.assertEqual(Premio.objects.filter(empleado__isnull=True).count(), 0)
