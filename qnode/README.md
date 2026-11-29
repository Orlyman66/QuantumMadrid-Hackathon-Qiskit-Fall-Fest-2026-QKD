# qnode · Guía de ejecución

`qnode` es el nodo QKD de 3 capas del equipo. La **Capa 1** (Aplicación: MPC y réplica) y la **Capa 2** (Integración: ETSI GS QKD 014, AES-256-GCM y mTLS) cifran los mensajes con claves que genera la **Capa 3** (Física: BB84 y KME).
La arquitectura está en [`docs/architecture/README.md`](../docs/architecture/README.md).

Índice:
1. [Instalación](#1-instalación)
2. [Demo principal: Alice → Bob](#2-demo-principal-alice--bob) · [interfaz web](#22-interfaz-web-para-la-presentación)
3. [Demo de seguridad de las capas 1 y 2](#3-demo-de-seguridad-de-las-capas-1-y-2)
4. [Estudio BB84 con Qiskit e IBM Quantum](#4-estudio-bb84-con-qiskit-e-ibm-quantum)
5. [Google Colab](#5-google-colab)
6. [Tests y calidad](#6-tests-y-calidad)
7. [Qué no funciona todavía](#7-qué-no-funciona-todavía)
8. [Problemas frecuentes](#8-problemas-frecuentes)

---

## 1. Instalación

Requisitos: **Python ≥ 3.10** y `git`. Todos los comandos se ejecutan desde la raíz del repositorio.

```bash
python3 -m venv venv
source venv/bin/activate                  # Windows: venv\Scripts\activate
pip install -e . -e "./qnode[physical,dev]"
```

Se instalan dos paquetes:

| Paquete | Qué es |
|---|---|
| `.` (raíz) | El **simulador ETSI 014 + QRNG** proporcionado por la organización. `qnode` lo usa como KME en el modo `sim` y como QRNG |
| `./qnode` | Nuestro nodo |

Extras de `qnode`:
- `physical`: Qiskit, `qiskit-ibm-runtime`, matplotlib y pandas. Solo hace falta para el estudio BB84 y el Colab.
- `dev`: pytest, ruff, mypy e import-linter.

Para la demo principal basta con `pip install -e . -e ./qnode`, sin extras.

---

## 2. Demo principal: Alice → Bob

Simula el flujo completo en un solo proceso. Levanta dos KMEs (uno por nodo) y luego:
1. Genera las claves con BB84 y las deposita en los KMEs.
2. Alice pide una clave con `enc_keys` (ETSI 014) y cifra el mensaje con AES-256-GCM.
3. El paquete viaja por el canal clásico.
4. Bob recupera la clave con `dec_keys` y descifra.

```bash
python -m qnode.main --mode bb84
```

Salida esperada (abreviada):

```
-- Capa Física: distribución de clave BB84 --
  [1] QRNG: 32768 bits + bases para Alice, 32768 bases para Bob
  [2] Canal cuántico + sifting: 16318/32768 bits con base coincidente
  [3] QBER=2.28% sobre 4079 bits de test | cota superior Z=2.83% X=4.30% (umbral 8 %)
  [3] Cascade: 233 errores corregidos, 2290 bits filtrados en 5 pasadas
  [3] Amplificación Toeplitz: presupuesto secreto 6688 bits -> 26 claves de 256 bits | Alice == Bob: True
  [4] 26 claves depositadas en KME-A y KME-B
-- Alice (Nodo A) --
  [6] ETSI 014 enc_keys -> key_ID=...
  [8] Canal clásico -> {"key_ID": "...", "nonce": "...", "ciphertext": "..."}
-- Bob (Nodo B) --
  [8] Integración -> Aplicación: 'Hello World'
== OK: Bob recibió exactamente el mensaje de Alice ==
   La clave usada es la de BB84: True
```

### Modos

| Comando | Qué demuestra |
|---|---|
| `python -m qnode.main` | **Modo `sim`** (por defecto): los KMEs son el simulador proporcionado. BB84 se ejecuta, pero la clave que cifra la genera el simulador. ⚠️ No es segura: el simulador deriva la clave del `key_ID`, que viaja en claro |
| `python -m qnode.main --mode bb84` | **Modo `bb84`**: la clave de BB84 es la que cifra el mensaje |
| `python -m qnode.main --mode bb84 --eve` | Un espía intercepta y reenvía los qubits: el QBER sube al ~25 % y se **aborta** |
| `python -m qnode.main --mode bb84 --noise 0.002 --reconciler hamming` | Reconciliación Hamming del equipo (solo funciona con QBER ≲ 0,5 %) |
| `python -m qnode.main --key-file key_BB84.json` | Usa una clave exportada desde el [Colab](#5-google-colab) en vez de ejecutar BB84 |

### Opciones

| Opción | Por defecto | Descripción |
|---|---|---|
| `--mode {sim,bb84}` | `sim` | Origen de la clave de cifrado (ver tabla anterior) |
| `--message TEXTO` | `Hello World` | Mensaje que Alice envía a Bob |
| `--qubits N` | `32768` | Qubits por lote BB84. **Usa ≥ 16384**: con menos, la muestra de test no basta para acotar el QBER y el lote se aborta a menudo |
| `--noise P` | `0.02` | Probabilidad de error por qubit en el canal. Hasta ~0,04 funciona; a partir de ~0,06 se aborta (umbral del 8 % sobre la cota superior) |
| `--eve` | desactivado | Espía intercept-resend |
| `--reconciler {cascade,hamming}` | `cascade` | Algoritmo de corrección de errores |
| `--key-file FICHERO` | — | Clave BB84 en formato `key_BB84.json`. Implica `--mode bb84` |
| `--kme-a-url`, `--kme-b-url` | — | Usar KMEs ya arrancados en vez de levantarlos en el proceso |

### Con KMEs externos (el simulador por HTTPS)

En dos terminales:

```bash
qstart-https-service --port 22222        # KME de Alice
qstart-https-service --port 22223        # KME de Bob
```

Y en una tercera:

```bash
python -m qnode.main --kme-a-url https://127.0.0.1:22222 --kme-b-url https://127.0.0.1:22223
```

El simulador usa un certificado autofirmado y la demo no lo verifica. Solo es aceptable en desarrollo (riesgo R11).
Swagger del simulador: https://127.0.0.1:22222/docs

### 2.2 Interfaz web para la presentación

La misma demo, en el navegador y con un clic por escenario:

```bash
python -m qnode.ui                 # abre http://127.0.0.1:8000
python -m qnode.ui --port 8080 --no-browser
```

- **Escenarios en un clic**:
  - ✅ *Canal normal*: el mensaje llega.
  - 🕵️ *Con espía*: se aborta por un QBER de ~25 %.
  - 📡 *Ruido alto*: se aborta por superar el 8 %.
  - 🧪 *Simulador ETSI*: modo `sim`.
- **Controles**: mensaje, origen de la clave, ruido (0-12 %), qubits, corrección de errores y espía.
- **Resultado** en tres tarjetas, Capa Física → Alice → Bob, con un aviso verde o rojo. En la tarjeta de Alice se ve el JSON que viaja por el canal clásico (`key_ID`, `nonce` y criptograma), para enseñar que la clave nunca viaja.
- *Salida completa de `qnode.main`*: la misma salida de la terminal, para quien quiera el detalle.

Por debajo llama a `qnode.main.run()`, exactamente igual que `python -m qnode.main`. Solo escucha en `127.0.0.1` y ejecuta una demo cada vez. No necesita internet.

---

## 3. Demo de seguridad de las capas 1 y 2

Dos nodos (CPD1 y CPD2) con **mTLS real (TLS 1.3)** entre ellos y un KME en memoria:

```bash
python -m qnode.node.demo_capas12
```

Muestra tres escenas:
1. Réplica de una copia de seguridad HSM, con verificación SHA-256.
2. Co-firma MPC 2-de-2: ningún nodo conoce el secreto por separado.
3. **7 ataques bloqueados**:

| Ataque | Respuesta |
|---|---|
| Cabecera manipulada en tránsito | 422 |
| Reenvío de un sobre ya entregado | 400 |
| Conexión sin certificado | rechazo TLS |
| Certificado de otra CA | rechazo TLS |
| Suplantación con un certificado válido | 403 |
| Certificado revocado | 403 |
| Cliente KME sin CA | configuración rechazada |

Los certificados de desarrollo se generan en un directorio temporal. No se versionan.

---

## 4. Estudio BB84 con Qiskit e IBM Quantum

Reproduce el análisis del equipo (Q-Sentinel):
- Ataque óptimo de Eve.
- Controlador adaptativo de bits de test.
- Generación de clave y aborto con un canal degradado.
- Comprobación del KME.
- Validación con Qiskit y, opcionalmente, ejecución en un QPU real.

```bash
python -m qnode.physical.experiments.bb84_study              # NumPy/SciPy (segundos)
python -m qnode.physical.experiments.bb84_study --qiskit     # + validación Qiskit Statevector
python -m qnode.physical.experiments.bb84_study --hardware   # + QPU real de IBM (consume cuota, ver 4.1)
```

Opciones:
- `--out DIR`: carpeta de resultados; por defecto `results_bb84/`.
- `--shots N`: disparos por circuito en el QPU; por defecto 2048.
- `--backend NOMBRE`: QPU concreto. Si se omite, se usa el menos ocupado.
- `--no-plots`: no genera gráficas.

El comando termina con error si falla alguna comprobación.

Resultados en `results_bb84/` (ignorado por git):

| Fichero | Contenido |
|---|---|
| `summary.json` | Resumen y comprobaciones (`checks`) |
| `eve_optimum.json`, `eve_sweep.csv`, `eve.png` | Ataque óptimo de Eve (Holevo) |
| `controller.csv`, `validation.csv`, `controller.png` | Controlador adaptativo |
| `key_demo.json`, `key_abort.json` | Lote aceptado y lote abortado. Solo contienen huellas SHA-256, nunca las claves |
| `kme.json` | Garantías del KME: misma clave, entrega única, 503 al agotarse |
| `qiskit.csv`, `ibm_hardware.csv`, `external.json` | Qiskit e IBM |

### 4.1 Ejecución en un ordenador cuántico real de IBM (`--hardware`)

Con `--hardware`, el estudio envía a un **QPU real de IBM Quantum** los 4 circuitos BB84 (estados Z0, Z1, X0 y X1) con el ataque de Eve al 8 %. Después mide el QBER que ve Bob en la máquina física y lo compara con el teórico.

> ⚠️ **Consume cuota de tu cuenta IBM** (4 circuitos × `--shots`) y puede tardar desde segundos hasta bastantes minutos, según la cola del QPU.

**Paso 1 · Guardar las credenciales (una sola vez por máquina).** Necesitas la *API key* y el *CRN* de tu instancia, que están en https://quantum.cloud.ibm.com. Se guardan en `~/.qiskit/` y nunca en el código:

```bash
python -c 'from qiskit_ibm_runtime import QiskitRuntimeService as S; S.save_account(channel="ibm_quantum_platform", token=input("API key: "), instance=input("CRN: "), overwrite=True)'
```

**Paso 2 · Ejecutar:**

```bash
python -m qnode.physical.experiments.bb84_study --qiskit --hardware                     # QPU menos ocupado
python -m qnode.physical.experiments.bb84_study --qiskit --hardware --backend ibm_fez   # QPU concreto
python -m qnode.physical.experiments.bb84_study --qiskit --hardware --shots 4096        # más precisión
```

**Lo que verás por pantalla.** Cada fase de la ejecución en IBM se anuncia con el prefijo `[IBM]`:

```
[IBM] Conectando con IBM Quantum (cuenta guardada)...
[IBM] QPU menos ocupado: ibm_fez (156 qubits, 12 trabajos en cola)
[IBM] Circuitos BB84 (Z0, Z1, X0, X1) con el ataque de Eve transpilados para ibm_fez: profundidad 152-152
[IBM] Trabajo enviado a ibm_fez: job ID d4k2xq8...  (4 circuitos x 2048 shots)
[IBM] Puedes seguirlo en https://quantum.cloud.ibm.com/workloads
[IBM] Esperando a que el QPU ejecute el trabajo (la cola puede tardar minutos)...
[IBM] Ejecutado en el QPU ibm_fez. QBER de Bob por estado:
[IBM]   Z0: medido 13.38% | teórico  8.00% | diferencia (ruido del hardware) +5.38%
[IBM]   Z1: medido 14.26% | teórico  8.00% | diferencia (ruido del hardware) +6.26%
[IBM]   X0: medido 15.14% | teórico  8.00% | diferencia (ruido del hardware) +7.14%
[IBM]   X1: medido 15.72% | teórico  8.00% | diferencia (ruido del hardware) +7.72%
[IBM] QBER medio en ibm_fez: 14.62% (umbral de aborto BB84: 8 %)
{
  "checks": { "demo_accepted": true, "stress_aborted": true, "kme_ok": true, "controller_safe": true },
  "external": {
    "qiskit": { "backend": "Qiskit Statevector", "holevo": 0.40217919020227305, "reference": 0.4021791902022729 },
    "hardware": { "status": "executed", "backend": "ibm_fez", "job_id": "d4k2xq8...", "shots": 2048,
                  "qber_mean": 0.1462, "qber_ideal_mean": 0.08 }
  }
}
```

> Los valores de ejemplo salen de `FakeFez`, el simulador que publica IBM con el **modelo de ruido real de `ibm_fez`**. En la máquina real, los números, la cola y el job ID serán los tuyos.

**Cómo interpretarlo:**
- **`teórico 8.00%`** es el error que introduce, por sí solo, el ataque de Eve que modela el circuito.
- **`medido`** es lo que obtiene Bob en el QPU: el ataque de Eve más el **ruido físico** del hardware (puertas, decoherencia y lectura). El circuito de 3 qubits se descompone en unas 150 capas de puertas nativas, así que ese ruido se nota: unos +5 a +8 puntos.
- Como el medido supera el 8 %, **un enlace con ese canal abortaría la generación de clave**. Es el comportamiento esperado: el experimento *caracteriza* el canal en hardware real, no genera la clave (eso lo hace `run_bb84`).
- Si sale `"hardware": {"status": "error", "message": ...}`, el mensaje indica la causa: credenciales, cuota agotada o QPU no disponible. Las comprobaciones locales (`checks`) siguen siendo válidas.

**Dónde queda el resultado:**
- `results_bb84/ibm_hardware.csv`: una fila por estado, con QPU, job ID, shots, QBER medido y teórico, profundidad y recuentos.
- `results_bb84/external.json`: el resumen.
- En la web de IBM, *Workloads*, puedes buscar el job ID para ver los detalles del trabajo.

---

## 5. Google Colab

Abre [`qnode/notebooks/BB84_IBM_Colab.ipynb`](notebooks/BB84_IBM_Colab.ipynb) en Colab (*Archivo → Subir cuaderno*, o desde GitHub) y ejecuta las celdas en orden:

1. **Instalación**: clona la rama `RamaAlex` del repositorio, que **tiene que estar subida a GitHub**, e instala los paquetes.
2. **Simulación**: el estudio con Qiskit Statevector.
3. **IBM**: pide la API key y el CRN de forma interactiva, elige el QPU menos ocupado, ejecuta los circuitos y dibuja el QBER medido frente al teórico.
4. **Clave**: ejecuta BB84, exporta `key_BB84.json` y descarga los resultados.

Después, en local:

```bash
python -m qnode.main --key-file key_BB84.json
```

> ⚠️ `key_BB84.json` contiene la clave **en claro**. Está en `.gitignore`: no la subas y bórrala tras usarla.
> El hardware de IBM *caracteriza* el canal (QBER con el ataque de Eve); la clave sale de la simulación BB84. Por eso el fichero lleva `mode: DEMO_ONLY`.

---

## 6. Tests y calidad

Desde la carpeta `qnode/`:

```bash
cd qnode
python -m pytest -q tests          # 56 pasan · 10 omitidos (fixtures pendientes del KME del Equipo 3)
ruff check src tests --exclude src/qnode/integration/routers
mypy src --ignore-missing-imports --exclude integration/routers --python-version 3.12
lint-imports                       # las capas solo se comunican por qnode.contracts
```

| Fichero de tests | Qué cubre |
|---|---|
| `tests/test_capa1_aplicacion.py` | Secret sharing, MPC y réplica |
| `tests/test_capa2_integracion.py` | AAD, anti-replay, mTLS, suplantación y revocación |
| `tests/test_capa3_bb84.py` | Seguridad, reconciliación, BB84, controlador, fichero de clave y Qiskit |
| `tests/test_ui.py` | Interfaz web: página, escenario normal, espía y validación |
| `tests/contract/` | Contratos C1 (canal seguro) y C2 (KME) que debe cumplir toda implementación |

---

## 7. Qué no funciona todavía

| Pieza | Estado |
|---|---|
| `docker compose up` y los comandos `qnode-node` / `qnode-kme` | **No funcionan**: `node/main.py`, `node/bootstrap.py` y `NodeSettings.from_env()` son esqueletos (`NotImplementedError`). Hoy todo se ejecuta en un proceso con `python -m qnode.main` o `qnode.node.demo_capas12` |
| Canal clásico entre procesos en `qnode.main` | En el proceso. El canal HTTPS/mTLS entre nodos sí existe y se usa en `demo_capas12` |
| OT y ledger (Capa 1) | Esqueleto |
| `--hardware` en IBM real | Implementado y probado con `FakeFez` (modelo de ruido de `ibm_fez`); falta una ejecución con credenciales reales |
| Fixtures C2 contra el KME BB84 por HTTP | Pendiente (los 10 tests omitidos) |

---

## 8. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `ABORTADO: ... muestra de test insuficiente ...: envía más qubits` | Con pocos qubits la cota estadística del QBER supera el 8 % aunque el canal esté bien. Usa `--qubits 16384` o más |
| `ABORTADO: ... posible espía` sin `--eve` | `--noise` demasiado alto (≳ 0,06). Es el comportamiento correcto: el protocolo no puede garantizar la clave |
| `Presupuesto secreto insuficiente` con `--reconciler hamming` | Hamming filtra 3/7 de la clave por pasada. Usa `--noise 0.002` o el reconciliador `cascade` |
| `ModuleNotFoundError: quantummadrid_upm_hackathon_...` | Falta instalar el simulador: `pip install -e .` desde la raíz |
| `ModuleNotFoundError: qiskit` | Falta el extra: `pip install -e "./qnode[physical]"` |
| Conflicto de versiones de `pydantic` al instalar Qiskit | Instala todo en el mismo comando (`pip install -e . -e "./qnode[physical,dev]"`), así pip elige una versión de `qiskit-ibm-runtime` compatible con `pydantic~=2.12` |
| Se queda en `[IBM] Conectando...` y sale `"message": "Unable to find account..."` | No hay credenciales guardadas: haz el paso 1 de la sección 4.1 |
| `"hardware": {"status": "error", ...}` con otro mensaje | Cuota agotada, QPU no disponible o nombre de `--backend` inexistente: el `message` indica cuál |
| El Colab no encuentra la rama | Haz `git push origin RamaAlex` antes de ejecutar la celda de instalación |
