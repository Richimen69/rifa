import json
import threading
from unittest import skipUnless

from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from . import services
from .models import Empleado, Premio


def crear(n):
    """n empleados y n regalos: todos reciben."""
    Empleado.objects.bulk_create([Empleado(nss=f"{i:011d}", nombre=f"Empleado {i} Prueba") for i in range(1, n + 1)])
    Premio.objects.bulk_create([Premio(nombre=f"Regalo {i}") for i in range(n)])


class ParticiparTests(TestCase):
    def setUp(self):
        crear(5)

    def test_un_premio_y_misma_respuesta_al_repetir(self):
        p1, ya1 = services.participar("00000000001")
        p2, ya2 = services.participar("00000000001")
        self.assertFalse(ya1)
        self.assertTrue(ya2)
        self.assertEqual(p1.pk, p2.pk)
        self.assertTrue(p1.folio)

    def test_todos_reciben_distinto_y_luego_se_acaba(self):
        ids = {services.participar(f"{i:011d}")[0].pk for i in range(1, 6)}
        self.assertEqual(len(ids), 5)
        Empleado.objects.create(nss="99999999999", nombre="Extra")
        with self.assertRaises(services.RifaError) as e:
            services.participar("99999999999")
        self.assertEqual(e.exception.codigo, "sin_premios")

    def test_nss_no_registrado(self):
        with self.assertRaises(services.RifaError):
            services.participar("12312312312")

    def test_api_y_bloqueo_por_intentos(self):
        c = Client(enforce_csrf_checks=False)
        r = c.post("/api/participar/", json.dumps({"nss": "00000000002"}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["tipo"], "regalo")
        for _ in range(8):
            c.post("/api/participar/", json.dumps({"nss": "55555555555"}), content_type="application/json")
        r = c.post("/api/participar/", json.dumps({"nss": "00000000003"}), content_type="application/json")
        self.assertEqual(r.status_code, 429)

    def test_anular_libera_premio(self):
        p, _ = services.participar("00000000004")
        services.anular_participacion(Empleado.objects.get(nss="00000000004"))
        p.refresh_from_db()
        self.assertIsNone(p.empleado_id)

    @override_settings(RIFA={**services.settings.RIFA, "INICIO": "2099-01-01T00:00"})
    def test_rifa_cerrada(self):
        r = Client().post("/api/participar/", json.dumps({"nss": "00000000001"}), content_type="application/json")
        self.assertEqual(r.status_code, 403)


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
                # cada empleado manda 2 clics seguidos (doble clic)
                for _ in range(2):
                    p, _ = services.participar(f"{i:011d}")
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
