# Prueba en placa: E1-PB-LECA-PRP01 en la malla del LabECA (2026-12-14)

Grupo de IC4 2026 (@MatiLang1, @AndresFranco1). Con la cátedra (@mwanzenried).

Primera prueba de la hoja de presencia en la malla real. La Raspberry Pi 4 con la cámara detecta
personas y le manda a la hoja una línea por UART (`P1 72`, `P0`, `U`). La hoja la publica por la
malla del LabECA hasta AURA. Se usó el código del #60 (commit `56e45f4`, `PROJECT_VER` 1.0.0).

**Resultado: ✅ la hoja entró a la malla, la cátedra le hizo el alta y le asignó el aula, y las
mediciones llegaron a AURA.**

- La hoja eligió padre y quedó conectada en **9,4 s** desde el arranque, y recibió la hora de la red.
- Al asignarle el aula en AURA pasó a **modo aula**, con todo el tráfico por el concentrador.
- El paso a 1 se publicó **en 0,06 s** desde la línea de la Pi. El paso a 0 se publicó a los
  **30,06 s y 30,01 s** del `P0`, que es el `delay_off_s` por defecto.
- **Ningún dato perdido:** las 4 mediciones registradas tuvieron su `AURA confirmó`, entre 0,22 s
  y 1,47 s después, y la cola volvió siempre a 0.

## Cómo se probó

| | |
|---|---|
| Malla | La del LabECA: raíz, concentrador y AURA de la cátedra. No se armó un banco propio |
| Grabación | Compilamos el código del PR con el ID y la clave de la malla del LabECA que nos pasó la cátedra (en `config_local.h`, que no se versiona). Firmamos con la clave de prueba del grupo y grabamos por USB con `erase-flash` |
| La hoja | ESP32-C3 SuperMini (`mac-44b176086e5c`), alimentada por USB desde una notebook para ver el monitor, y cableada a la Pi (UART 115200 8N1: TX de la Pi al GPIO4, RX al GPIO5, GND) |
| La Pi | Raspberry Pi 4, cámara CSI OV5647, `mccv-edge`: `db` y `egress` en Docker con `/dev/serial0`, y `presence-core` nativo con Picamera2 y NanoDet |
| Alta | La cátedra asignó la placa a PRP01 y al aula desde AURA |
| Horario | De 19:36 a 20:20, hora de Argentina |

## Resultados

| # | Prueba | Esperado | Resultado |
|---|---|---|---|
| 1 | Entrada a la malla | La hoja encuentra un padre y se conecta | ✅ 19:36. Eligió la raíz (capa 1, canal 6, RSSI −69) y quedó en capa 2, con envío directo a la raíz. Antes hubo 4 reintentos (`reason:201`) en menos de 1 s. Recibió la hora: las mediciones salen con `ts` |
| 2 | Alta y aula | Aparece en «Placas sin asignar», se asigna a PRP01 y al aula, pasa a modo aula y siguen llegando datos | ✅ ~20:14. `Conectada a <concentrador> - capa 3 - MODO AULA`. Después siguieron llegando 1 y 0 |
| 3 | Presencia 1 | Persona frente a la cámara: `presencia: 1` con `conf_pct` enseguida | ✅ Dos veces (`P1 46` y `P1 65`): la medición se armó a los 0,06 s de la línea |
| 4 | Presencia 0 con retardo | Sin personas: `presencia: 0` recién después de `delay_off_s` (30 s) | ✅ Dos veces: 30,06 s y 30,01 s desde el `P0`. A eso se suman los 20 s que espera la Pi (`ABSENCE_PERSISTENCE_SEC`) antes de mandar `P0` |
| 5 | Repetición sin cambios | Sin cambios, repite cada `intervalo_s` (300 s) | No se probó |
| 6 | Cámara caída | Alerta `sensor` `sin_respuesta`; al volver, `recuperada` | No se probó en la malla (ver abajo) |
| 7 | Reinicio sin alerta falsa | Se reinicia la hoja con la Pi andando: ninguna alerta en AURA | No se probó |
| 8 | `set_config` inválido | `rechazado` con motivo; después uno válido: `aplicado` | No se probó |
| 9 | Ningún dato perdido | Cada `Medición guardada` tiene su confirmación de AURA | ✅ 4 de 4, confirmadas entre 0,22 s y 1,47 s después |

### Extractos

La hoja entrando a la malla. Las direcciones MAC van tapadas
([extracto completo](evidencia/01-entrada-malla.txt)):

```
I (817) NODO_MESH: Sin aula: busco la raíz o un concentrador
I (8627) NODO_MESH: Padre elegido (SIN AULA, envío directo): <raíz> capa 1, canal 6, RSSI -69
W (8637) NODO_MESH: Este IDF rechaza MESH_LEAF en set_parent: se usa MESH_NODE con el AP silenciado
I (9447) NODO_MESH: Conectada a <raíz> - capa 2 - envío directo a la raíz
I (10987) NODO_MESH: Hora recibida: las mediciones ya salen con ts
```

La Pi arrancando el core, a las 19:48 ([extracto](evidencia/02-pi-core.txt)):

```
19:48:14 CAMERA_STARTED backend picamera2 (OV5647), 640x480
19:48:16 STATE_CHANGED unknown -> true (presence_confirmed, 2 frames), confidence 0.50
19:48:16 EGRESS_SEND_OK / DB_WRITE_OK
19:48:16 HOJA_LINE_BUILT linea "P1 50", uart:true, values {presencia:1, conf_pct:50}
```

Presencia y ausencia en el monitor de la hoja, de 19:58 a 20:00
([captura](evidencia/03-presencia-ausencia.png), [texto](evidencia/03-presencia-ausencia.txt)):

```
I (61818)  PRESENCIA: Pi: P0
I (91878)  NODO_MESH: Medición guardada {"presencia":0}, en cola 1          <- 30,06 s después del P0
I (92098)  NODO_MESH: AURA confirmó 84cb0702-..., quedan 0                  <- 0,22 s
I (93818)  PRESENCIA: Pi: P1 46
I (93878)  NODO_MESH: Medición guardada {"presencia":1,"conf_pct":46}, en cola 1
I (94098)  NODO_MESH: AURA confirmó 8c5c776c-..., quedan 0
I (139868) PRESENCIA: Pi: P0
I (169878) NODO_MESH: Medición guardada {"presencia":0}, en cola 1          <- 30,01 s
I (170098) NODO_MESH: AURA confirmó 2b337f31-..., quedan 0
I (195828) PRESENCIA: Pi: P1 65
I (195878) NODO_MESH: Medición guardada {"presencia":1,"conf_pct":65}, en cola 1
I (197348) NODO_MESH: AURA confirmó edfd370d-..., quedan 0
```

![Monitor de la hoja: presencia, ausencia con retardo y confirmaciones de AURA](evidencia/03-presencia-ausencia.png)

El paso a modo aula, a las 20:14 ([extracto](evidencia/04-modo-aula.txt)):

```
I (54244) NODO_MESH: Conectada a <concentrador> - capa 3 - MODO AULA (todo pasa por el concentrador)
```

## Lo que observamos

1. **Los nombres de los secretos de la malla no coinciden con la plantilla.** Nos pasaron el ID y la
   clave como `MESH_ID {...}` y `MESH_CLAVE`, y la hoja espera `MESH_ID_BYTES` (los 6 bytes sin llaves)
   y `MESH_AP_PASS`, como dice `main/config_local.ejemplo.h`. El primer build falló con
   `'MESH_ID_BYTES' undeclared`. Con los nombres de la plantilla compiló y entró a la malla al primer
   intento. **Sugerencia:** usar los mismos nombres en el material que la cátedra entrega a los grupos.
2. **El monitor solo muestra los cambios.** La Pi repite la línea cada 5 s, pero la hoja imprime
   `Pi: ...` solo cuando el estado cambia, y las alertas no se imprimen. Sin acceso al tablero de AURA,
   la forma de verificar desde el grupo es la línea `AURA confirmó ...`.
3. **Los reinicios de la hoja durante la sesión fueron manuales, no del firmware.** En la sesión
   apretamos el botón RST de la C3 varias veces. Por eso el contador del monitor vuelve a cero entre las capturas
   (en `03` marca 61 s a las ~19:58, y en `04` marca 54 s a las ~20:14). La línea de modo aula de
   `04` es la reconexión después de uno de esos reinicios, no un efecto del alta: asignar el aula
   solo desconecta la hoja para que vuelva a elegir padre (`aula_cambiar()` en `nodo_mesh.c`). No
   guardamos la línea `rst:0x...` de esos arranques. En los reinicios no hubo datos falsos y la hoja
   siguió publicando.

## Lo que no se probó

- **Repetición cada 300 s, reinicio sin alerta falsa y `set_config`** (pruebas 5, 7 y 8): no hubo
  tiempo en la sesión.
- **Cámara caída** (prueba 6): queda para la revisión previa a la mesa. Desde el 15/12, `mccv-edge`
  manda `U` si la lectura de la Pi tiene 15 s sin renovarse, y systemd reinicia el core si se cae.
  La hoja no cambia: con `U` genera `sensor` `sin_respuesta` como antes. Esa parte se prueba con la
  Pi y queda registrada en el informe del grupo, sección 11.4 (`mccv-edge`, `docs/informe.pdf`).

## Conclusión

La hoja con el código del #60 funciona en la malla de la cátedra. Entra sola, AURA la detecta y
la cátedra la da de alta, y publica `presencia` 1 y 0 con el retardo de ausencia esperado, sin
perder mediciones.
