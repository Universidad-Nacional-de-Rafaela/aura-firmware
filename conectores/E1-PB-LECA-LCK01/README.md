# E1-PB-LECA-LCK01 — conector del gabinete de lockers del pañol

Procesa lo que manda la hoja del gabinete de lockers del pañol del LabECA (ESP32-C3 SuperMini,
hoja de la mesh): una placa, 4 lockers. Para cada locker, el estado de la puerta y de la cerradura.

## Campos

Tienen que coincidir con lo que manda el firmware (`values`, contrato v4.7, propuesto en el PR del
dispositivo). Son estados: solo se guardan 0 y 1.

| Campos | Unidad | Rango | |
|---|---|---|---|
| `puerta_1` a `puerta_4` | 0/1 | 0 o 1 | 1 = abierta (microswitch libre), 0 = cerrada |
| `cerradura_1` a `cerradura_4` | 0/1 | 0 o 1 | 1 = energizada (la puerta se puede abrir), 0 = trabada |

Un valor intermedio (por ejemplo 0.5) está dentro del rango pero no es un estado: el conector lo
quita. Un campo de un locker que no existe (`puerta_5`) no está declarado y AURA no lo guarda. Si
en una muestra no queda ningún estado válido, la descarta (`sin_estados_validos`).

## Alertas

`intrusion`, `arranque_puerta_abierta`, `puerta_abierta`, `puerta_cerrada` y `limite_pulsos` las
emite la placa, con los tipos del contrato v4.5 (§3.5) y el número de locker en `details.puerta`
(ver la ficha en [`dispositivos/E1-PB-LECA-LCK01/`](../../dispositivos/E1-PB-LECA-LCK01/)). El
conector no las repite.

### Después de un corte

Si la placa se reinicia o se queda sin conexión, al volver manda `arranque_puerta_abierta` por cada
locker abierto: ella no puede saber si esa apertura era legítima. El conector lo recompone con el
historial de las mediciones. Un **corte** es un hueco entre mediciones de más de 3 `intervalo_s`
(del config vigente; 30 s si no está). En el primer dato después del hueco, por cada locker abierto:

| Antes del corte | Qué hace el conector |
|---|---|
| cerrado | alerta **`abierto_en_corte`** (`high`): se abrió mientras la placa no lo veía (por ejemplo, con la cerradura sin energía en un corte de luz). El mensaje dice el locker y cuánto duró el hueco |
| abierto, y esa apertura empezó con su `cerradura_<n>` en 1 (un pulso pedido, hasta 8 s antes) | nada: es la misma apertura autorizada, que sigue. Lo anota en el log |
| abierto sin pulso | nada: la placa ya mandó `intrusion` cuando pasó |

Las consultas al historial van siempre acotadas (en AURA, una serie sin `desde` trae hasta 10 000
puntos de 90 días). Con un locker abierto, cada medición pide solo el último umbral (3
`intervalo_s`): si trae algo, no hubo corte. Solo si viene vacía busca el último valor hasta 24 h
atrás; si tampoco hay nada, no alerta y queda la `arranque_puerta_abierta` de la placa. El estado de
la cerradura se pide en una ventana de 8 s.

**Lo que falta del lado de AURA** (no entra en este conector ni en el SDK de hoy):

- **Ver las alertas de la placa.** El SDK solo le pasa al conector los `data`. Con un
  `al_recibir_alerta(alerta, ctx)`, el conector podría leer `arranque_puerta_abierta` y su
  `details.reinicio` y cruzarlos con lo de arriba: un locker abierto con `reinicio: ota` o
  `watchdog` (la luz no se cortó) no pudo abrirse durante el corte.
- **El préstamo.** Las reglas del préstamo viven en el sistema de lockers del grupo. Cuando la
  apertura remota esté habilitada, el cruce más fuerte es con el último `abrir` **aplicado** a ese
  locker (AURA lo tiene en su registro de comandos, con su `command_id`) y con el préstamo en curso
  del sistema de lockers: una puerta abierta durante un préstamo queda como parte de ese préstamo, y
  no como un evento desconocido. Para eso, el contexto del conector tendría que poder leer los
  últimos comandos del dispositivo.

## Probarlo

Desde la raíz del repo:

```
python -m unittest discover -s conectores\E1-PB-LECA-LCK01\tests
python herramientas\correr_conector.py conectores\E1-PB-LECA-LCK01 --archivo conectores\E1-PB-LECA-LCK01\tests\mensajes_ejemplo.jsonl --subproceso
```

`tests/mensajes_ejemplo.jsonl` es una apertura del locker 2 armada a mano con el formato de
`data` del gateway (cerrado, pulso, abierto con el pulso ya cortado, cerrado); se reemplaza por
mensajes reales del banco cuando estén las pruebas.
