"""Tests del conector. Correr desde la raíz del repo:

    python3 -m unittest discover -s conectores/E1-PB-LECA-LCK01/tests
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CARPETA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CARPETA.parent.parent / "comun" / "python"))   # aura_sdk
from aura_sdk import ContextoDePrueba, Mensaje, cargar_conector, procesar  # noqa: E402

CERRADO = {f"puerta_{i}": 0 for i in range(1, 5)} | {f"cerradura_{i}": 0 for i in range(1, 5)}


T0 = datetime(2026, 11, 26, 18, 0, tzinfo=timezone.utc)


def msg(values, ingest_id="id-1", s=0):
    return Mensaje(hw_id="mac-000000000000", values=values, ingest_id=ingest_id,
                   ts=T0 + timedelta(seconds=s))


def estado(**cambios):
    return CERRADO | cambios


class Conector(unittest.TestCase):
    def setUp(self):
        self.manifiesto, self.conector = cargar_conector(CARPETA)
        self.ctx = ContextoDePrueba(self.manifiesto)

    def test_declara_los_ocho_campos(self):
        r = procesar(self.conector, self.ctx, msg(CERRADO))
        self.assertEqual(r.resultado, "persistido")
        for campo in CERRADO:
            self.assertEqual([v for _, v in self.ctx.serie(campo)], [0], campo)

    def test_guarda_cada_locker_por_separado(self):
        r = procesar(self.conector, self.ctx, msg(CERRADO | {"puerta_3": 1, "cerradura_3": 1}))
        self.assertEqual(r.resultado, "persistido")
        self.assertEqual([v for _, v in self.ctx.serie("puerta_3")], [1])
        self.assertEqual([v for _, v in self.ctx.serie("cerradura_3")], [1])
        self.assertEqual([v for _, v in self.ctx.serie("puerta_1")], [0])

    def test_un_valor_fuera_de_rango_no_se_guarda(self):
        r = procesar(self.conector, self.ctx, msg({"puerta_1": 2, "cerradura_1": 0}))
        self.assertEqual(r.resultado, "persistido")
        self.assertEqual(self.ctx.serie("puerta_1"), [])
        self.assertEqual([v for _, v in self.ctx.serie("cerradura_1")], [0])

    def test_un_valor_intermedio_no_es_un_estado(self):
        r = procesar(self.conector, self.ctx, msg({"puerta_2": 0.5, "cerradura_2": 0}))
        self.assertEqual(r.resultado, "persistido")
        self.assertEqual(self.ctx.serie("puerta_2"), [])

    def test_sin_ningun_estado_valido_se_descarta(self):
        r = procesar(self.conector, self.ctx, msg({"puerta_1": 0.5, "cerradura_1": 7}))
        self.assertEqual(r.resultado, "descartado")

    def test_un_locker_que_no_existe_no_se_guarda(self):
        r = procesar(self.conector, self.ctx, msg({"puerta_1": 0, "puerta_5": 1}))
        self.assertEqual(r.resultado, "persistido")
        self.assertEqual([v for _, v in self.ctx.serie("puerta_1")], [0])
        with self.assertRaises(KeyError):              # puerta_5 no está en el manifiesto
            self.ctx.serie("puerta_5")

    def test_una_apertura_completa_del_locker_2(self):
        """Cerrado, pulso, abierto (corte al abrir), cerrado: se guardan los estados en orden."""
        with open(CARPETA / "tests" / "mensajes_ejemplo.jsonl", encoding="utf-8") as f:
            for linea in f:
                d = json.loads(linea)
                ts = datetime.fromisoformat(d["ts"].replace("Z", "+00:00"))
                r = procesar(self.conector, self.ctx,
                             Mensaje(hw_id="mac-000000000000", values=d["values"],
                                     ingest_id=d["ingest_id"], ts=ts))
                self.assertEqual(r.resultado, "persistido")
        self.assertEqual([v for _, v in self.ctx.serie("puerta_2")], [0, 0, 1, 0])
        self.assertEqual([v for _, v in self.ctx.serie("cerradura_2")], [0, 1, 0, 0])
        self.assertEqual([v for _, v in self.ctx.serie("puerta_1")], [0, 0, 0, 0])



class DespuesDeUnCorte(unittest.TestCase):
    """El locker aparece abierto en el primer dato después de un hueco: qué pasó durante el corte."""

    def setUp(self):
        self.manifiesto, self.conector = cargar_conector(CARPETA)
        self.ctx = ContextoDePrueba(self.manifiesto, config={"intervalo_s": 30})
        self.n = 0

    def mandar(self, s, **cambios):
        self.n += 1
        r = procesar(self.conector, self.ctx, msg(estado(**cambios), ingest_id=f"id-{self.n}", s=s))
        self.assertEqual(r.resultado, "persistido")

    def tipos(self):
        return [a.tipo for a in self.ctx.alertas]

    def test_cerrado_antes_y_abierto_despues_de_un_corte(self):
        self.mandar(0)
        self.mandar(30)
        self.mandar(600, puerta_2=1)                   # 9,5 min sin datos y el 2 aparece abierto
        self.assertEqual(self.tipos(), ["abierto_en_corte"])
        self.assertIn("Locker 2", self.ctx.alertas[0].mensaje)

    def test_apertura_autorizada_que_sigue_despues_del_corte(self):
        self.mandar(0)
        self.mandar(10, cerradura_3=1)                 # pulso pedido
        self.mandar(11, puerta_3=1)                    # abre; la placa corta el pulso al abrir
        self.mandar(500, puerta_3=1)                   # corte y vuelve: sigue abierto
        self.assertEqual(self.tipos(), [])

    def test_intrusion_que_sigue_despues_del_corte_no_se_repite(self):
        self.mandar(0)
        self.mandar(20, puerta_1=1)                    # abierto sin pulso: la placa ya mandó intrusion
        self.mandar(500, puerta_1=1)
        self.assertEqual(self.tipos(), [])

    def test_sin_corte_no_revisa(self):
        self.mandar(0)
        self.mandar(40, puerta_4=1)                    # 40 s: menos de 3 intervalos
        self.assertEqual(self.tipos(), [])

    def test_el_umbral_sigue_al_intervalo_configurado(self):
        self.ctx = ContextoDePrueba(self.manifiesto, config={"intervalo_s": 600})
        self.mandar(0)
        self.mandar(900, puerta_2=1)                   # 15 min, con medición cada 10 min: no es corte
        self.assertEqual(self.tipos(), [])

    def test_un_pulso_viejo_no_autoriza_una_apertura_nueva(self):
        self.mandar(0, cerradura_1=1)                  # pulso a las 18:00:00
        self.mandar(3)
        self.mandar(60, puerta_1=1)                    # se abre un minuto después, sin pulso
        self.mandar(600, puerta_1=1)
        self.assertEqual(self.tipos(), [])             # ya era intrusión (la avisó la placa)

    def test_sin_historial_reciente_no_alerta(self):
        self.mandar(0)
        self.mandar(30 * 3600, puerta_2=1)             # 30 h sin datos: fuera de la ventana de 24 h
        self.assertEqual(self.tipos(), [])

    def test_las_consultas_al_historial_van_siempre_acotadas(self):
        """En AURA, una serie sin `desde` trae 90 días: nunca se pide así."""
        pedidos = []
        original = self.ctx.serie

        def serie(campo, desde=None, hasta=None):
            pedidos.append((campo, desde, hasta))
            return original(campo, desde=desde, hasta=hasta)

        self.ctx.serie = serie
        self.mandar(0)
        self.mandar(10, cerradura_3=1)
        self.mandar(11, puerta_3=1)
        for s in range(41, 400, 30):                   # 12 mediciones con el locker abierto
            self.mandar(s, puerta_3=1)
        self.mandar(900, puerta_3=1)                   # y un corte
        self.assertTrue(pedidos)
        for campo, desde, hasta in pedidos:
            self.assertIsNotNone(desde, campo)
            self.assertLessEqual(hasta - desde, timedelta(hours=24))
        # Sin corte, una sola consulta corta por medición; el corte suma la de 24 h y la del pulso
        largas = [p for p in pedidos if p[2] - p[1] > timedelta(minutes=5)]
        self.assertEqual(len(largas), 1)


if __name__ == "__main__":
    unittest.main()
