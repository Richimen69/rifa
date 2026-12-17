import json
import threading
from datetime import date, timedelta
from unittest import skipUnless

from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from . import importar, services
from .models import Empleado, Premio

BASE = date(2001, 1, 1)


def dm(i):
    """(día, mes) distinto para cada i (hasta 365)."""
    d = BASE + timedelta(days=i * 3 % 365)
    return d.day, d.month


def txt(i):
    d, m = dm(i)
    return f"{d:02d}-{m:02d}"


def crear(n):
    """n empleados (cumpleaños distintos) y n regalos: todos reciben."""
    Empleado.objects.bulk_create([Empleado(dia=dm(i)[0], mes=dm(i)[1], nombre=f"Empleado {i} Prueba") for i in range(1, n + 1)])
    Premio.objects.bulk_create([Premio(nombre=f"Regalo {i}") for i in range(n)])


def post(c, **data):
    return c.post("/api/participar/", json.dumps(data), content_type="application/json")


class ParseTests(TestCase):
    def test_dia_mes(self):
        for t, esp in [("15-03", (15, 3)), ("5/3", (5, 3)), ("05 03", (5, 3)), ("1503", (15, 3)),
                       ("29-02", (29, 2)), ("15-03-85", (15, 3)), ("15/03/1985", (15, 3)), ("1985-03-15", (15, 3))]:
            self.assertEqual(services.parse_dia_mes(t), esp, t)

    def test_invalidas(self):
        for t in ("", "31-02", "30-02", "15-13", "00-05", "abc", "1"):
            self.assertIsNone(services.parse_dia_mes(t), t)


class ParticiparTests(TestCase):
    def setUp(self):
        crear(5)

    def test_un_premio_y_misma_respuesta_al_repetir(self):
        p1, ya1 = services.participar(*dm(1))
        p2, ya2 = services.participar(*dm(1))
        self.assertFalse(ya1)
        self.assertTrue(ya2)
        self.assertEqual(p1.pk, p2.pk)
        self.assertTrue(p1.folio)

    def test_todos_reciben_distinto_y_luego_se_acaba(self):
        ids = {services.participar(*dm(i))[0].pk for i in range(1, 6)}
        self.assertEqual(len(ids), 5)
        Empleado.objects.create(dia=31, mes=12, nombre="Extra")
        with self.assertRaises(services.RifaError) as e:
            services.participar(31, 12)
        self.assertEqual(e.exception.codigo, "sin_premios")

    def test_fecha_no_registrada(self):
        with self.assertRaises(services.RifaError):
            services.participar(30, 12)

    def test_misma_fecha_pide_elegir(self):
        d = dm(1)
        otro = Empleado.objects.create(dia=d[0], mes=d[1], nombre="Gemelo Prueba")
        Premio.objects.create(nombre="Regalo extra")
        with self.assertRaises(services.ElegirEmpleado) as e:
            services.participar(*d)
        self.assertEqual(len(e.exception.opciones), 2)
        p, _ = services.participar(*d, empleado_id=otro.pk)
        self.assertEqual(p.empleado_id, otro.pk)
        with self.assertRaises(services.RifaError):
            services.participar(*d, empleado_id=999999)

    def test_api_formato_y_bloqueo_por_intentos(self):
        c = Client()
        r = post(c, fecha=txt(2))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["tipo"], "regalo")
        self.assertEqual(post(c, fecha="31-02").status_code, 400)
        for _ in range(8):
            post(c, fecha="30-12")
        self.assertEqual(post(c, fecha=txt(3)).status_code, 429)

    def test_api_elegir(self):
        d = dm(4)
        otro = Empleado.objects.create(dia=d[0], mes=d[1], nombre="Gemelo Api")
        Premio.objects.create(nombre="Regalo extra")
        c = Client()
        r = post(c, fecha=txt(4))
        self.assertEqual(r.status_code, 200)
        self.assertEqual({o["nombre"] for o in r.json()["elegir"]}, {"Empleado 4 Prueba", "Gemelo Api"})
        r = post(c, fecha=txt(4), empleado_id=otro.pk)
        self.assertEqual(r.json()["nombre"], "Gemelo Api")

    @override_settings(RIFA={**services.settings.RIFA, "REQUIERE_NUM_EMPLEADO": True})
    def test_numero_de_empleado(self):
        Empleado.objects.filter(dia=dm(5)[0], mes=dm(5)[1]).update(numero_empleado="A77")
        with self.assertRaises(services.RifaError):
            services.participar(*dm(5), "999")
        p, _ = services.participar(*dm(5), "a77")
        self.assertTrue(p.folio)

    def test_anular_libera_premio(self):
        p, _ = services.participar(*dm(4))
        services.anular_participacion(Empleado.objects.get(dia=dm(4)[0], mes=dm(4)[1]))
        p.refresh_from_db()
        self.assertIsNone(p.empleado_id)

    @override_settings(RIFA={**services.settings.RIFA, "INICIO": "2099-01-01T00:00"})
    def test_rifa_cerrada(self):
        self.assertEqual(post(Client(), fecha=txt(1)).status_code, 403)


class EntregaTests(TestCase):
    def setUp(self):
        crear(3)
        from django.contrib.auth.models import User
        User.objects.create_superuser("rh", "rh@x.com", "Clave12345")
        self.c = Client()
        self.c.login(username="rh", password="Clave12345")

    def test_entregar_y_deshacer_desde_panel(self):
        p, _ = services.participar(*dm(1))
        r = self.c.get("/panel/", {"q": p.folio.lower()})
        self.assertContains(r, p.folio)
        self.assertNotContains(r, "Empleado 2 Prueba")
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
        self.assertIsNone(p.entregado_en)

    def test_buscar_por_cumple_y_no_entregar_libres(self):
        p, _ = services.participar(*dm(2))
        r = self.c.get("/panel/", {"q": txt(2)})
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
            "nombre;fecha_nacimiento;numero_empleado\n"
            "Ana López;15-03;1\n"
            "Beto Ruiz;15/03/1985;2\n"
            "Ana López;15-03;1\n"
            "Mal Fecha;31-02;3\n"
        )
        self.assertEqual((r["creados"], r["existian"], len(r["errores"])), (2, 1, 1))
        self.assertEqual(Empleado.objects.filter(dia=15, mes=3).count(), 2)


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
                    p, _ = services.participar(*dm(i))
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
