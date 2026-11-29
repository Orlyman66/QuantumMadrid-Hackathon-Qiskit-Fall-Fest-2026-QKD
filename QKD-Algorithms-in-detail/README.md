# Q-Sentinel — Algoritmos QKD

Esta carpeta reúne los tres desarrollos de distribución cuántica de claves (QKD) del proyecto: BB84, DM-CV-QKD y un estudio de optimización variacional de la información accesible a Eve en CV-QKD.

**BB84 es el único módulo incorporado a las capas superiores en la versión final del proyecto.** El CV-QKD básico y la optimización CVQNN se conservan como desarrollos independientes para una futura integración. Los tres son prototipos de investigación y demostración, no sistemas de generación de claves certificados para producción.

## 1. Estructura y estado

| Archivo | Descripción | Estado en el proyecto |
|---|---|---|
| [`BB84.zip`](BB84.zip) | QKD de variables discretas, análisis de ataques de Pauli, control adaptativo y clave de demostración. | Única fuente QKD incorporada a las capas superiores. |
| [`CV_QKD.zip`](CV_QKD.zip) | QKD fotónico con modulación QPSK, detección heterodina y posprocesado LDPC/Toeplitz. | Prototipo autónomo; no integrado. |
| [`cvqnn-qkd.zip`](cvqnn-qkd.zip) | Optimización variacional del ataque compatible con las estadísticas de un canal CV-QKD. | Estudio autónomo; no integrado con CV-QKD ni con la aplicación final. |

Descomprimir cada ZIP y consultar su README interno para los detalles técnicos. Se recomienda crear entornos Python separados para los módulos.

## 2. BB84 — variables discretas

### Qué hace

Modela los cuatro estados de BB84 en las bases Z y X y el canal de fotones individuales ideales. Calcula la información de Holevo de Eve para ataques colectivos de Pauli y maximiza esta información dentro de las restricciones impuestas por los QBER de ambas bases. Un controlador adaptativo decide si acepta un bloque (`PASS`) o lo retiene (`HOLD`) y amplía el número de pilotos cuando es necesario.

La demostración de clave utiliza bits y errores simulados clásicamente, reconciliación Hamming(7,4), verificación y amplificación de privacidad Toeplitz. Qiskit permite validar los circuitos del modelo de ataque; IBM Quantum es opcional para comprobar el QBER de Bob en una QPU, no para generar la clave adjunta.

### Archivos

| Archivo | Función |
|---|---|
| `BB84/BB84_IBM_Qiskit.py` | Implementación del modelo, optimización de Eve, controlador, posprocesado, validación opcional con Qiskit/IBM y KME local de demostración. |
| `BB84/key_BB84.json` | Clave de demostración de 256 bits en Base64, con identificador y metadatos, disponible para las capas superiores. |
| `BB84/README.md` | Documentación específica de BB84 y de su interfaz. |

### Parámetros principales

| Parámetro | Valor por defecto | Significado |
|---|---|---|
| Bases | Z y X | Preparación y medida de qubits. |
| QBER para optimizar Eve | QX = QZ = 8 % | Restricciones del ataque de Pauli estudiado. |
| `FEC` | 1,16 | Ineficiencia de corrección de errores en la estimación asintótica. |
| `Q_ABORT` | 8 % | Umbral de aceptación del prototipo. |
| Controlador | 48 bloques de 200.000 señales | Evalúa un canal simulado variable; usa 25 % o 75 % de pilotos. |
| Probabilidad de detección | 0,2 · T | Eficiencia idealizada del detector y transmisividad del canal del controlador. |
| QBER de la demostración | 0,2 %; estrés: 12 % | Comprueba aceptación y aborto en escenarios sintéticos. |
| Pruebas de la clave | 30.000 observaciones por base | Estimación de errores con límites superiores binomiales. |
| Bits brutos / salida | 28.000 / 256 | Material para reconciliación y extracción. |
| Verificación / reserva | 64 / 128 bits | Comprobación de coincidencia y margen didáctico. |
| Semillas / shots | 2026 (clave), 42–46 (controlador); 2048 por defecto | Reproducibilidad clásica y mediciones opcionales en hardware. |

### Ejecución y salida

Desde `BB84/`, en un entorno Python:

```bash
python -m pip install numpy scipy matplotlib
python BB84_IBM_Qiskit.py
```

Para validar el circuito con Qiskit (instalación opcional):

```bash
python -m pip install qiskit qiskit-ibm-runtime
python BB84_IBM_Qiskit.py --qiskit
```

`--hardware --shots 2048` solicita una ejecución real en IBM y requiere una cuenta configurada; consume cuota. `--serve-demo` inicia el KME HTTP local en el puerto 8765. La ejecución normal guarda informes JSON, CSV y gráficas en `results_bb84/`, incluidos el análisis de Eve, el controlador, la validación y los casos de aceptación/aborto. Consultar `external.json` para comprobar las ejecuciones opcionales.

La interfaz `key_demo()` devuelve `(resultado, clave)`; la clave aceptada contiene 32 bytes. El JSON adjunto ofrece `key_ID`, `protocol`, `key`, `key_bits`, `encoding`, `status` y los indicadores de demostración. Las capas superiores pueden decodificar su campo `key` de Base64 a bytes. El programa normal no vuelve a escribir ese JSON de clave: genera informes públicos de la demostración. El KME local también permite una recuperación por participante y comprueba tokens y repetición de solicitudes.

Resultado comprobado: clave de 256 bits, BER bruto de 0,1893 %, 12.064 bits de fuga pública contabilizada, cero errores residuales y rechazo del caso de estrés. La clave coincide con la del JSON entregado. **Es reproducible con semilla fija y está publicada en claro (Base64); solo sirve para pruebas.** El KME local no implementa TLS ni acredita conformidad ETSI.

## 3. DM-CV-QKD — variables continuas con Xanadu

### Qué hace

Simula con Strawberry Fields (backend `gaussian`) la preparación de estados coherentes QPSK, las pérdidas de una fibra y la detección heterodina de Bob. A partir de los pilotos estima la ganancia, la varianza observada, el QBER y la información mutua. Después realiza reconciliación directa LDPC, verifica la coincidencia, calcula Holevo para pérdidas puras y extrae una clave de demostración mediante Toeplitz si el presupuesto lo permite. No utiliza Qiskit, IBM Quantum, Classiq ni el optimizador CVQNN.

### Archivos

La carpeta ejecutable de `CV_QKD.zip` es `CV_QKD_Basico_Dos_Graficas/CV_QKD_Basico/`.

| Archivo | Función |
|---|---|
| `physical.py` | Bits privados de Alice, mapeo Gray, estados coherentes, canal óptico, heterodina y decodificación/LLR. |
| `parametros.py` | Configuración física, estadística, posprocesado y barrido. |
| `estimation.py` | Calibración, métricas de pilotos, intervalos de Hoeffding y cota de Fano. |
| `postprocessing.py` | Síndromes LDPC, belief propagation, verificación y hash Toeplitz. |
| `security.py` | Holevo mediante matriz de Gram del entorno y presupuesto nominal de demostración; sin optimización externa de Eve. |
| `reference_curve.py` | SKR analítica de referencia frente a distancia y cálculo del corte. |
| `cvqkd.py` | `prepare_run()`, `finalize_key()` y `generate_key()`; coordina el protocolo. |
| `graficas.py` | Constelación y SKR; exporta figuras y CSV de datos públicos. |
| `integration.py` | Exporta metadatos públicos; no constituye un KME ni conecta con la aplicación. |
| `ejecutar.py`, `ejemplo.py` | Entrada principal y alias de ejecución. |
| `CV_QKD_Basico.ipynb` | Ejecución guiada usando los mismos módulos. |
| `verificar_entorno.py`, `requirements.txt` | Comprobación de dependencias y versiones. |
| `test_cvqkd.py`, `test_postprocessing.py`, `test_reference_curve.py` | Pruebas de protocolo, posprocesado y cálculos analíticos. |
| `README.md`, `PARAMETROS_Y_MODELO.md`, `CAMBIOS_Y_VALIDACION.md` | Documentación específica y validación. |
| `ejemplo_validado/`, `resultados/` | Figuras PNG/PDF, CSV de pilotos y SKR, e informes `resumen.json`; el primer directorio conserva una ronda de validación y el segundo una ejecución posterior. |

### Parámetros principales

| Parámetro | Valor | Implicación física o algorítmica |
|---|---|---|
| Fibra: distancia y atenuación | 1 km; 0,2 dB/km | Fijan la transmisividad nominal T = 10^(-0,02 L); 0,95499 a 1 km. |
| Amplitud α | 1,6 | 2,56 fotones medios por pulso; afecta a la distinguibilidad para Bob y Eve. |
| Modulación | QPSK Gray: 00, 01, 11, 10 | Dos bits por pulso; fases 0°, 90°, 180°, 270°. |
| Canal / detección | Pérdidas puras, heterodina ideal, fase sincronizada | Sin exceso de ruido ni imperfecciones de detector; varianza por componente de la muestra = 0,5. |
| Tamaño de bloque | 40.000 bits / 20.000 pulsos | Compromiso entre estadística y coste de simulación. |
| Reparto | 5 % calibración, 15 % evaluación, 80 % clave | 1.000, 3.000 y 16.000 símbolos respectivamente; proporciones fijas. |
| `CONFIDENCE_DELTA` | 0,01 | Intervalos diagnósticos conjuntos para dos observables bajo iid; no parámetro de seguridad composable. |
| LDPC | Grado 3, margen 0,12, máximo 100 iteraciones | Corrección dispersa basada en fiabilidad de las medidas y QBER superior. |
| Verificación / reserva | 64 / 128 bits | Verificación Toeplitz y margen de presupuesto didáctico. |
| `OUTPUT_BITS` | 256 | Longitud objetivo de la clave de demostración. |
| Barrido SKR | 0–250 km, paso 0,1 km | 2.501 puntos analíticos, no rondas de Strawberry Fields. |

La atenuación es un valor nominal representativo de fibra de telecomunicaciones; el resto de elecciones no son parámetros óptimos ni normativos. Las constantes se pueden revisar en `parametros.py`; cambiar el modelo de ruido o la reconciliación requiere adaptar la física y la seguridad.

### Ejecución y salida

Desde `CV_QKD_Basico/`, con **Python 3.10** y las versiones del archivo de dependencias (Strawberry Fields 0.23.0):

```bash
python -m pip install -r requirements.txt
python -m pip check
python verificar_entorno.py
python ejecutar.py
```

Alternativamente, ejecutar todas las celdas de `CV_QKD_Basico.ipynb` con ese mismo intérprete. `python ejecutar.py --sin-ventanas` guarda los archivos sin abrir ventanas.

Se generan dos figuras en `resultados/`: `01_constelacion.png` (muestras públicas de SF a 1 km) y `02_skr_vs_distancia.png` (referencia analítica entre 0 y 250 km), también en PDF. Los CSV `pilotos_evaluacion.csv` y `skr_referencia.csv` contienen sus datos; `resumen.json` informa de las métricas y del estado de extracción, sin guardar la clave.

La SKR de referencia es `0,8 · max(0, I_hard(A;B) − χ(A:E))`, en bits por pulso enviado, con reconciliación directa ideal. Para estos parámetros vale aproximadamente 0,6573 a 1 km y se anula a 4,17 km; no representa la tasa efectiva LDPC ni el alcance universal de CV-QKD. La ronda de `ejemplo_validado/` obtuvo QBER 5,72 % y 256 bits coincidentes; `resultados/` contiene otra ronda con QBER 6,20 % y 256 bits. El QBER teórico es 5,90 %.

Para **futuras integraciones**, `from cvqkd import generate_key; result = generate_key()` simula una ronda sin gráficas. Si `result["status"] == "demo_key_ready"`, `result["key_bytes"]` contiene la clave (32 bytes); en caso de aborto es `None`. Se pueden proporcionar bits privados uniformes e independientes (confirmando `input_private_iid=True`) o dejar que el módulo los genere; también admite `FiberConfig`. El notebook conserva el mismo resultado en memoria. Esta interfaz **no se conectó a las capas superiores** en la versión final.

## 4. CVQNN — optimización variacional de Eve para CV-QKD

### Qué hace

Estudia el peor estado cuántico compatible con las estadísticas de un canal CV-QKD QPSK. Un circuito variacional de cuatro modos genera un estado puro; al trazar dos modos de purificación se obtiene una matriz de densidad de Alice y Bob. Mediante L-BFGS-B y un lagrangiano aumentado se buscan parámetros que minimicen la entropía condicional `H(Z|E)` (incertidumbre de Eve sobre el símbolo discretizado de Bob), sujetos a restricciones de traza, marginal de Alice y momentos de número de fotones por estado. Se descuenta una penalización por truncamiento y la fuga de reconciliación para estimar la SKR.

Se trata de una simulación clásica de una red cuántica variacional con generadores truncados, no de una ejecución fotónica en Xanadu o en una QPU. El código compara con referencias analíticas de canal gaussiano. No transmite bits ni extrae claves.

### Archivos

| Archivo en `cvqnn-qkd/` | Función |
|---|---|
| `src/model.py` | Canal, operadores de medida heterodina por sectores, restricciones físicas, entropía y corrección de truncamiento. |
| `src/cvqnn.py` | Circuito de interferómetros, squeezing, desplazamiento y Kerr; propagación y gradientes. |
| `src/variational_optimization.py` | Minimización de H(Z\|E) con restricciones y reutilización de la solución anterior. |
| `src/gaussian.py` | Referencias analíticas de modulación gaussiana y QPSK (hard/soft decoding). |
| `src/distance_sweep.py` | Ejecuta el estudio de distancia y guarda entropía, restricciones, fuga y tasas. |
| `src/plots.py` | Configura parámetros, lanza el barrido y genera las gráficas comparativas. |
| `src/draw_cvqnn.py` | Representa la arquitectura del circuito. |
| `requirements.txt`, `README.md`, `.gitignore` | Dependencias, documentación y exclusión de archivos locales. |
| `results/vqa_fast_results.csv` | Resultados numéricos del estudio incluido. |
| `figures/vqa_fast_plots.png`, `figures/cvqnn_circuit.png`, `figures/cvqnn_circuit.pdf` | Comparativa de tasas y entropías, y diagrama del circuito. |

### Parámetros principales

| Parámetro | Valor | Significado |
|---|---|---|
| α / exceso de ruido ξ | 0,6 / 0,01 | 0,36 fotones medios por pulso; canal gaussiano con ruido referido a la entrada. |
| Atenuación / distancia | 0,2 dB/km; 0–50 km cada 5 km | Transmisividad del modelo y barrido variacional; referencias gráficas cada 0,5 km. |
| β | 0,95 | Eficiencia supuesta de reconciliación. |
| Truncamiento N | 2 | Niveles Fock desplazados 0, 1, 2 para Bob; espacio finito de cálculo. |
| Circuito | 4 modos, dimensiones (4, 3, 4, 3), 6 capas | Dos subsistemas y dos de purificación; 312 parámetros variacionales. |
| Optimización | Semilla 0; máximo 20 pasos externos y 250 iteraciones internas | Búsqueda numérica con inicio desde la solución de la distancia anterior. |
| Margen / tolerancia | 0,99 / 2e-5 | Holgura de las restricciones y criterio de convergencia entropía. |

### Ejecución y salida

Desde `cvqnn-qkd/`:

```bash
python -m pip install -r requirements.txt
python src/plots.py
python src/draw_cvqnn.py
```

Necesita NumPy, SciPy, pandas y Matplotlib. La entrada actual son parámetros y estadísticas teóricas del canal (`alpha`, `alpha_i`, `T`, `xi`, `N`, `beta_ec`), no las muestras de `CV_QKD.zip`. Devuelve estimaciones de H(Z|E), violación de restricciones, penalización Δ(W), fuga y SKR en bits/símbolo. El CSV incluido da una SKR variacional de 0,151 a 0 km, 0,062 a 10 km y 0,00254 a 50 km. **El mínimo variacional puede sobreestimar la tasa:** no es una cota inferior certificada. No se puede interpretar la diferencia con las referencias como una mejora demostrada del alcance o de la seguridad.

## 5. Relación entre módulos y trabajo futuro

```text
VERSIÓN FINAL
BB84 ── clave de demostración ──> capas superiores / aplicación

DESARROLLO FUTURO (no implementado)
CV-QKD ── estadísticas del canal ──> CVQNN / análisis de Eve
   ^                                 |
   └──── evaluación de seguridad ────┘
   |
   └── clave verificada de demostración ──> capas superiores / aplicación
```

La conexión futura exigiría unificar la amplitud, los parámetros de ruido y las convenciones de medida; obtener de pilotos las restricciones con incertidumbre estadística; y adaptar la reconciliación. En particular, el módulo básico usa **reconciliación directa y χ(A:E)**, mientras que CVQNN analiza el símbolo de Bob mediante **H(Z|E)**, correspondiente a un planteamiento de reconciliación inversa. Sus tasas tienen diferentes hipótesis y normalización (por pulso enviado frente a por símbolo), por lo que no deben combinarse directamente ni utilizarse para autorizar una clave sin una evaluación de seguridad adecuada. Tras validar una interfaz común y el posprocesado, se plantearía su conexión al gestor de claves y a la aplicación final.

**Alcance y publicación:** todos los resultados son de demostración; no acreditan seguridad de clave finita, una distribución óptica real ni ventaja cuántica. El ZIP de CV-QKD contiene además un `.venv/` local y `__pycache__/`: no son código del proyecto ni entornos portables. Es preferible excluirlos de GitHub y recrear los entornos a partir de las dependencias. No publicar credenciales de IBM ni claves reales.
