"""Conector de E1-PB-LECA-LCK01 — gabinete de lockers del pañol (LabECA).

Una placa, 4 lockers. Guarda el estado de la puerta de cada locker (microswitch, puerta_1 a
puerta_4) y de su cerradura (energizada o no, cerradura_1 a cerradura_4). Son estados, no
magnitudes: solo valen 0 y 1. Un valor intermedio (0.5) entra en el rango del manifiesto pero no
es un estado, así que se quita antes de guardar.

Las alertas de la puerta (intrusion, arranque_puerta_abierta, puerta_abierta, puerta_cerrada,
limite_pulsos, con details.puerta) las emite la placa (contrato §3.5): el conector no las repite.

Lo que sí hace es recomponer qué pasó con un locker que aparece abierto después de un corte (la
placa se reinició o estuvo sin conexión). La placa manda arranque_puerta_abierta porque ella no
puede saberlo; el conector tiene el historial de las mediciones y lo cruza:

  - Antes del corte el locker estaba CERRADO y ahora está abierto: se abrió mientras la placa no
    lo veía (por ejemplo, con la cerradura sin energía durante un corte de luz). Alerta
    abierto_en_corte (high).
  - Antes del corte ya estaba abierto, y esa apertura empezó con su cerradura energizada (un
    pulso pedido): es la misma apertura autorizada, que sigue. No hay alerta: se anota en el log.
  - Antes del corte ya estaba abierto, sin pulso: la placa ya avisó con intrusion en su momento.
    No se repite.

"Corte" es un hueco en las mediciones más largo que CORTES_INTERVALOS intervalos (intervalo_s del
config vigente; la placa manda una medición completa cada intervalo_s y otra en cada cambio).

Las consultas al historial van siempre acotadas: en AURA, una serie sin "desde" trae hasta 10 000
puntos de 90 días. Primero se pide solo el último umbral: si trae algo, no hubo corte (el caso de
todos los días, con un locker abierto). Solo si viene vacía se busca el último valor más atrás,
dentro de HISTORIAL_MAX_H horas.
"""
from datetime import timedelta

from aura_sdk import Conector

CANT_LOCKERS = 4
INTERVALO_DEFECTO_S = 30
CORTES_INTERVALOS = 3          # hueco > 3 intervalos = la placa no estuvo viendo los lockers
PULSO_PREVIO_S = 8             # pulso de hasta 5 s + 3 s de gracia de la placa
HISTORIAL_MAX_H = 24           # cuánto se busca hacia atrás después de un corte


class ConectorGabinete(Conector):
    def al_recibir_datos(self, msg, ctx):
        estados = {campo: valor for campo, valor in msg.values.items()
                   if not isinstance(valor, bool) and valor in (0, 1)}
        if not estados:
            ctx.descartar("sin_estados_validos")
            return
        self._revisar_corte(estados, msg.ts, ctx)
        ctx.guardar_medicion(estados, msg.ts)

    # ----- después de un corte -----

    def _revisar_corte(self, estados, ts, ctx):
        if ts is None:
            return
        intervalo = ctx.config_vigente().get("intervalo_s", INTERVALO_DEFECTO_S)
        if not isinstance(intervalo, (int, float)) or isinstance(intervalo, bool) or intervalo <= 0:
            intervalo = INTERVALO_DEFECTO_S
        umbral = timedelta(seconds=CORTES_INTERVALOS * intervalo)

        for n in range(1, CANT_LOCKERS + 1):
            if estados.get(f"puerta_{n}") != 1:
                continue
            campo = f"puerta_{n}"
            if ctx.serie(campo, desde=ts - umbral, hasta=ts):
                continue                                   # hubo datos hace poco: no hubo corte
            previo = ctx.serie(campo, desde=ts - timedelta(hours=HISTORIAL_MAX_H), hasta=ts)
            if not previo:
                ctx.log.info("Locker %d: abierto sin datos en las últimas %d h; queda la alerta de la placa",
                             n, HISTORIAL_MAX_H)
                continue
            ultimo_ts, ultimo = previo[-1]
            hueco = int((ts - ultimo_ts).total_seconds())
            if ultimo == 0:
                ctx.alertar("abierto_en_corte", "high",
                            f"Locker {n}: se abrió durante un corte de {hueco} s")
            elif self._abrio_con_pulso(n, previo, ctx):
                ctx.log.info("Locker %d: sigue la apertura autorizada de antes del corte (%d s)", n, hueco)
            else:
                ctx.log.info("Locker %d: sigue abierto desde una intrusión ya avisada", n)

    @staticmethod
    def _abrio_con_pulso(n, serie, ctx):
        """True si la apertura en curso empezó con la cerradura de ese locker energizada.
        `serie` es la de la puerta, ya acotada; la de la cerradura se pide en una ventana de 8 s."""
        inicio = None
        for t, v in reversed(serie):                       # el último 0 -> 1 de la puerta
            if v == 1:
                inicio = t
            else:
                break
        if inicio is None:
            return False
        desde = inicio - timedelta(seconds=PULSO_PREVIO_S)
        return any(v == 1 for _, v in ctx.serie(f"cerradura_{n}", desde=desde, hasta=inicio))
