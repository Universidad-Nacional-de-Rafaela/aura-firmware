# E1-PB-LECA-PRP01 — Presencia de personas por cámara (MCCV)

| | |
|---|---|
| **Ubicación** | Edificio 1, planta baja, LabECA (a confirmar con la cátedra) |
| **Responsable** | Grupo MCCV, Ingeniería en Computación IV 2026: `MatiLang1`, `AndresFranco1` |
| **Estado** | en desarrollo |
| **Instalado** | todavía no |
| **Transporte** | mesh ESP-WIFI-MESH (interior), según [ADR-003](../../docs/adr/ADR-003-dos-transportes-mesh-interior-lorawan-exterior.md) y [ADR-007](../../docs/adr/ADR-007-mesh-en-esp-idf-con-concentrador-por-aula.md) |
| **Contrato que implementa** | [`CONTRATO_MQTT.md`](../../docs/CONTRATO_MQTT.md) v4.5 |
| **Basado en** | [`Mesh_Red_Completa/Mesh3_Hoja`](../../Mesh_Red_Completa/Mesh3_Hoja/) |
| **Códigos anteriores** | ninguno |

## Qué hace

Informa si hay personas en el aula. La detección la hace una Raspberry Pi 4 con cámara (código
en el repo del grupo, `mccv-edge`); la Pi le pasa el estado a esta hoja por UART y la hoja lo
publica por la mesh. Una Pi sin cámara confiable, o desconectada, no genera datos falsos: la
hoja avisa con la alerta `sensor`.

**Privacidad.** En la instalación del aula, la Pi procesa los cuadros en memoria con la
vista previa desactivada (`PREVIEW_ENABLED=0`). No guarda ni transmite imágenes o video. La
línea UART lleva el estado de presencia y el puntaje cuando corresponde. Durante pruebas de
banco se puede habilitar `/preview`. En ese modo el core conserva en RAM el JPEG del último
cuadro analizado y lo sirve por HTTP local sin escribirlo en disco. El cartel del aula avisa
que la cámara detecta presencia sin grabar ni transmitir imágenes.

## Hardware

| Componente | Modelo | Conexión |
|---|---|---|
| Placa | ESP32-C3 SuperMini, `hw_id` `mac-44b176086e5c` | USB a la Pi (alimentación) |
| Detector | Raspberry Pi 4 + cámara, corre `mccv-edge` | UART: Pi GPIO14 TXD (pin 8) → C3 **GPIO4** (RX); Pi GPIO15 RXD (pin 10) ← C3 **GPIO5** (TX); GND (pin 6) ↔ GND |
| LED | LED azul de la SuperMini | GPIO8: encendido = hay personas |

Las dos placas son de 3,3 V: se conectan directo. UART a 115200 8N1.

### Protocolo Pi → hoja

Una línea ASCII terminada en `\n`. La Pi la manda en cada cambio y la repite cada 5 s.

| Línea | Significa |
|---|---|
| `P1 72` / `P0 90` | hay / no hay personas, confianza 72 % / 90 % |
| `P1` / `P0` | igual, sin confianza |
| `U` | la cámara no da una lectura confiable |

Cualquier otra línea se descarta y se loguea (`protocolo_pi.c`, con tests de host en `tests/`).

## Lo que envía a AURA

Cada medición es un campo de `values` (contrato §3.1). Un sensor que falla no aparece.

| Campo | Unidad | Rango válido | Cada cuánto |
|---|---|---|---|
| `presencia` | 1 = hay personas, 0 = no hay | `0` / `1` | en cada cambio, y cada `intervalo_s` (300 s) si no cambia |
| `conf_pct` | % | 0 a 100 | junto con `presencia`, si la Pi la manda |

El `1` se publica enseguida. El `0` espera `delay_off_s` (30 s) con la Pi diciendo `P0` todo ese
tiempo, como el `delay_off_s` del LUZ01: si alguien sale de cuadro unos segundos no se publica un
`0` falso. Con valores por defecto son unas 300 mediciones por día más los cambios.

Alertas que emite (contrato §3.5): `sensor` con `campo: presencia` y `motivo: sin_respuesta`
cuando la Pi manda `U` o pasan 30 s sin una línea válida; `recuperada` cuando vuelve. Una vez
por cambio (`nodo_mesh_sonda`). Al arrancar, la sonda no se evalúa hasta que llega la primera línea
o pasan esos 30 s: un reinicio (OTA, corte de luz) no deja alertas.

## Configuración

Parámetros que acepta `set_config` (contrato §3.3), y el valor que usa esta placa.

| Parámetro | Rango | Valor en esta placa |
|---|---|---|
| `intervalo_s` | 30 a 3600 | 300 |
| `delay_off_s` | 0 a 600 | 30 |

Cualquier otro parámetro (salvo `aula`, que maneja la biblioteca) se rechaza con
`parametro_desconocido`. Un `params` que no es un objeto lo rechaza antes `nodo_mesh` con
`json_invalido`; si falta `params`, la respuesta es `params_invalido`. Los dos valores tienen que ser
enteros dentro del rango (si no, `intervalo_s_fuera_de_rango` o `delay_off_s_fuera_de_rango`); el rango
se compara antes de convertir el número (`main/config_validacion.h`, el del modelo PUE-RFID).
Los valores se guardan en NVS antes de aplicarse; si no se puede guardar,
responde `error_de_nvs` y no cambia nada. No acepta comandos propios.

## Compilar y probar

1. ESP-IDF 6.1. Copiar `main/config_local.ejemplo.h` como `main/config_local.h` y completar el
   ID y la clave de la mesh (los da la cátedra; no se sube).
2. `idf.py set-target esp32c3` y `idf.py build`. La imagen **tiene que ir firmada** aunque se grabe por
   USB (sin firma, la placa aborta al arrancar en `check_signature_on_update_check`). En el banco, con
   la clave de prueba del grupo (fuera del repo, `Mesh_Red_Completa/GUIA_NODOS_HOJA.md` §2.9):
   `python -m espsecure sign-data --version 2 --keyfile <ruta>/firma_prueba.pem --output build/firmado.bin build/aura-presencia.bin`,
   `mv -f build/firmado.bin build/aura-presencia.bin` y `idf.py -p <puerto> flash monitor`.
3. Tests de host del protocolo y de la validación de `set_config`: `make -C tests`.
4. Sin la Pi: conectar un adaptador USB-serie a GPIO4/GND y escribir `P1 72` + Enter. En el
   monitor se ve `Pi: P1 72` y, en el broker de banco, `hw/<hw_id>/data` con
   `{"presencia":1,"conf_pct":72}`. Dejar de escribir 30 s → alerta `sensor`.

## Notas

- El firmware es el mismo para cualquier aula: el aula la asigna AURA (`set_config {"aula": …}`).
- Tipo de firmware: `aura-presencia`, versión en `CMakeLists.txt`.
