# Arquitectura: comunicación segura Nodo A → Nodo B (MPC/OT · ETSI GS QKD 014 · BB84)

Diagramas:
- [`../../arquitectura_blockchain_cuantico.mmd`](../../arquitectura_blockchain_cuantico.mmd): visión general (la del equipo).
- [`01_componentes.mmd`](01_componentes.mmd): componentes, qué equipo es dueño de cada uno y qué contrato los une.
- [`02_secuencia_e2e.mmd`](02_secuencia_e2e.mmd): secuencia completa con el **canal cuántico** y el **canal clásico** separados.

## 0. Cómo ejecutarlo

> **Guía completa de instalación y ejecución: [`qnode/README.md`](../../qnode/README.md)**
> (demo Alice → Bob, demo de seguridad, estudio BB84 con Qiskit/IBM, Colab, tests y problemas frecuentes).

```bash
pip install -e . -e "./qnode[physical,dev]"
python -m qnode.main --mode bb84          # flujo completo: BB84 -> KMEs -> ETSI 014 -> AES-GCM
```

Flujo de `qnode/src/qnode/main.py`, paso a paso:

| Paso | Función | Equipo | Fichero |
|---|---|---|---|
| QRNG | `qrng_bits` | 3 | `physical/rng/qrng.py` |
| BB84 (canal, sifting, QBER con cotas de clave finita, Cascade/Hamming, Toeplitz) | `run_bb84` | 3 | `physical/bb84/protocol.py` |
| KME con almacén (opción B) | `create_store_kme_app` | 3 | `physical/kme/store_kme.py` |
| ETSI 014 + `addKeys` | `enc_keys`, `dec_keys`, `kme_add_key` | 2 | `integration/etsi014_client.py` |
| AES-256-GCM | `aes_gcm_encrypt`, `aes_gcm_decrypt` | 2 | `integration/cipher.py` |
| Canal clásico (v1 en proceso, JSON) | `transmit` | 2 | `integration/classical_channel.py` |
| Aplicación (luego MPC/OT) | `app_prepare`, `app_receive` | 1 | `application/messages.py` |

Las clases-esqueleto de las secciones siguientes son la evolución prevista (v2) de estas funciones.

## 1. Principio rector

Cada capa solo conoce **contratos** (`qnode/src/qnode/contracts/`), nunca las implementaciones de otra capa.
Lo hace cumplir `import-linter` (`[tool.importlinter]` en `qnode/pyproject.toml`). El único módulo que
conoce todas las implementaciones es el *composition root* `qnode/node/bootstrap.py`.

```
application ─┐
integration ─┼──► contracts   (única dependencia permitida entre equipos)
physical    ─┘
node/bootstrap ──► todo (cablea mock o real según configuración)
```

## 2. Contratos

| Id | Entre | Forma | Fichero | Mock para trabajar en paralelo |
|----|-------|-------|---------|--------------------------------|
| **C1** | Equipo 1 ↔ Equipo 2 | Python `Protocol` en el mismo proceso | `contracts/app_integration.py` | `mocks.LoopbackSecureChannel` |
| **C2** | Equipo 2 ↔ Equipo 3 | HTTP ETSI 014 (wire) + `KeyProviderPort` | `contracts/integration_kme.py` | **El simulador proporcionado** + `mocks.InMemoryKeyProvider` |
| **C3** | BB84 → KME (interno Equipo 3) | `QkdLinkPort` / `KeySinkPort` | `contracts/qkd_kme.py` | `mocks.FakeQkdLink` |
| **C4** | Integración A ↔ Integración B | HTTP JSON `SecureEnvelope` | `contracts/peer_envelope.py` | — (los dos extremos son del Equipo 2) |

### C1: Aplicación ↔ Integración
```python
SecureChannelPort.send(OutboundMessage) -> DeliveryReceipt      # implementa Equipo 2
MessageHandlerPort.on_message(InboundMessage) -> None           # implementa Equipo 1
```
La Aplicación envía y recibe **bytes opacos**. Nunca ve claves, key_IDs para cifrar ni AES.
Errores que puede recibir: `KeyExhaustedError` (reintentable), `PeerUnreachableError` (reintentable), `DeliveryRejectedError`.

### C2: Integración ↔ KME (ETSI GS QKD 014)
El KME BB84 del Equipo 3 debe ser un **drop-in replacement** del simulador: mismas rutas y el mismo JSON.
```
GET /api/v1/keys/{slave_SAE_ID}/enc_keys?number=1&size=256
GET /api/v1/keys/{master_SAE_ID}/dec_keys?key_ID=<uuid>
→ 200 {"keys":[{"key_ID":"<uuid>","key":"<base64 32B>"}]}
Errores acordados: 400 · 401 · 404 (key_ID desconocido) · 503 (pool agotado, Retry-After)
```
La suite `tests/contract/test_key_provider_contract.py` se ejecuta contra las tres implementaciones.

### C4: sobre entre nodos (canal clásico)
```json
{
  "header": {"version":1,"msg_id":"…","src_node":"A","dst_node":"B","src_sae_id":"sae-a",
             "dst_sae_id":"sae-b","key_ids":["…"],"cipher_suite":"AES-256-GCM",
             "content_type":"application/x-mpc-share","correlation_id":"mpc-42:r1",
             "metadata":{},"timestamp":"2026-11-28T10:00:00Z"},
  "nonce": "<b64 12B>",
  "ciphertext": "<b64 ct||tag>"
}
```
El `header` completo va como **AAD** en AES-GCM. La clave **nunca** viaja.

## 3. Estructura del repositorio (monorepo)

```
.
├── src/quantummadrid_upm_…_qkd/   # RECURSO PROPORCIONADO (simulador ETSI 014 + QRNG). No tocar.
├── arquitectura_blockchain_cuantico.mmd
├── docs/architecture/              # este documento + diagramas
├── docker-compose.yml              # perfiles: sim | bb84 (PENDIENTE: node/main.py aún es esqueleto)
├── docker/
│   ├── kme-sim.Dockerfile          # simulador proporcionado como KME
│   └── qnode.Dockerfile            # imagen única: qnode-node / qnode-kme
└── qnode/
    ├── pyproject.toml              # + import-linter (SoC)
    ├── src/qnode/
    │   ├── contracts/              # COMPARTIDO: C1, C2, C3, C4, errores
    │   ├── application/            # EQUIPO 1: service, mpc/, ot/, ledger/, api
    │   ├── integration/            # EQUIPO 2: secure_channel, kme_client, crypto/, envelope_codec,
    │   │                           #           replay_guard, peer_transport, peer_api
    │   ├── physical/               # EQUIPO 3: bb84/, kme/, rng/, optimization/
    │   ├── mocks/                  # un doble por contrato
    │   └── node/                   # composition root: config, bootstrap, main
    └── tests/contract/             # suites que toda implementación de un contrato debe pasar
```

Despliegue (objetivo; hoy no arranca porque `node/main.py` y `node/bootstrap.py` son esqueletos): `node-a` y `node-b` usan la **misma imagen** y solo cambian las variables `QNODE_*`.
Se comunican por la red `classical`. Los KMEs BB84 usan además la red `quantum` (canal cuántico simulado).

Hoja de ruta para no bloquearse:

| Semana | Equipo 1 | Equipo 2 | Equipo 3 |
|---|---|---|---|
| 1 | MPC/OT contra `LoopbackSecureChannel` | Cliente ETSI contra el **simulador**; AES-GCM; sobre C4 | BB84 puro (`postprocessing.py`) + KME con `FakeQkdLink` |
| 2 | Integración real (`channel=qkd`) | E2E A→B con `--profile sim` | KME pasa la suite C2; BB84 con Qiskit |
| 3 | Demo | Endurecimiento (mTLS, reintentos) | `--profile bb84`, Eve y QBER en la demo |

## 4. Riesgos arquitectónicos

| # | Riesgo | Impacto | Mitigación |
|---|--------|---------|------------|
| **R1** | **El simulador proporcionado no es seguro**: `dec_keys` calcula `Random(seed=key_ID.int)` (Mersenne Twister). Como el `key_ID` viaja en claro en el sobre, **cualquiera que vea el canal clásico puede recalcular la clave**. | Total en el perfil `sim` | Usarlo solo como mock funcional. En la demo, explicarlo y enseñar `--profile bb84`. Nunca presentarlo como seguro. |
| **R2** | **Desincronización de `key_ID`**: el KME-A entrega una clave que el KME-B todavía no tiene (BB84 terminó en A pero falta la confirmación en B). | 404 en `dec_keys` y mensaje perdido | Estado `PENDING→READY`: `enc_keys` solo entrega claves **confirmadas por ambos** KMEs. Si llega un 409 `KEY_NOT_AVAILABLE`, A reintenta con una clave nueva (`max_key_retries`). |
| **R3** | **Agotamiento del pool por MPC/OT**: OT y MPC son protocolos de muchas rondas, y una clave por mensaje vacía el pool más rápido de lo que BB84 simulado lo rellena. | 503 en cascada y protocolo MPC bloqueado | (a) `KeyPoolReplenisher` con *watermarks* bajo y alto. (b) Backoff con `retry_after`. (c) Si hace falta, usar la clave QKD como **clave de sesión** con un ratchet HKDF durante N mensajes, en vez de una clave por mensaje (decisión de equipo: más rendimiento a cambio de perder la propiedad "una clave por mensaje"). (d) Agrupar las rondas OT. |
| **R4** | **Reutilización de clave o nonce en AES-GCM** | Rompe la confidencialidad y la integridad | El KME marca `CONSUMED` y borra la clave. El emisor no cachea claves. Nonce aleatorio. Test de contrato `test_key_cannot_be_consumed_twice`. |
| **R5** | **Latencia de BB84 con Qiskit**: un circuito por qubit es inviable. | Rendimiento de claves muy bajo | Lotes de circuitos o un simulador *statevector* vectorizado. Ejecutar BB84 **fuera de la ruta crítica** (fase 0, asíncrona). Nunca hacer BB84 bajo demanda en `enc_keys`. |
| **R6** | **Canal clásico BB84 sin autenticar** | MITM: Eve suplanta a Bob y QKD no aporta nada | MAC (HMAC o Wegman-Carter) en `Bb84ClassicalMessage` con una clave pre-compartida inicial, y luego con claves reservadas del propio pool. |
| **R7** | **QBER alto, transitorio o por Eve** | Lotes descartados en bucle y pool vacío | Aborto si QBER > 11 %. Telemetría hacia `LinkOptimizer`. Exponer el estado en `/status` para que el Equipo 2 degrade de forma controlada. |
| **R8** | **AAD no canónica**: A y B serializan el header de forma distinta. | Fallo de tag en el 100 % de los mensajes, difícil de depurar | Un único `EnvelopeCodec.aad()` (JSON con claves ordenadas y sin espacios) y test de *golden bytes*. |
| **R9** | **Confusión de SAE IDs**: `enc_keys` lleva el **slave** (B) y `dec_keys` el **master** (A). | 401/404 | `src_sae_id` y `dst_sae_id` explícitos en el header. `PeerDirectory` como única fuente. |
| **R10** | **Replay del sobre** | Doble entrega de una share MPC | `ReplayGuard` (`msg_id` + ventana temporal) y estado `CONSUMED` del `key_ID`. |
| **R11** | **TLS autofirmado del simulador** | Tentación de `verify=False` permanente | CA propia de desarrollo montada en los contenedores. `verify=False` solo detrás de un *flag* explícito de desarrollo. |
| **R12** | **Fuga de claves en logs** (el simulador hace `logging.info(f'Generated QKD key {key}')`) | Exposición de claves | `QKey.material` con `repr=False`. No loguear DTOs de clave en `qnode`. |
| **R13** | **Dependencia circular en el bootstrap**: el canal necesita el handler y el handler necesita el canal. | Cableado frágil | Inyección diferida (setter o *lazy provider*) solo en `bootstrap.py`. |

## 5. Pendiente de definir
- Diseño concreto de MPC (aditivo o Shamir) y el protocolo OT (Equipo 1). Los esqueletos dejan las dos opciones abiertas.
- Endpoints exactos de la API proporcionada si difieren del simulador del repo (por ejemplo `/status` o POST en `dec_keys`).
- Política de claves: una por mensaje (por defecto) o clave de sesión con ratchet (R3).

## 6. Capas 1 y 2 implementadas (arquitectura QKD Gatekeeper)

Correspondencia con la arquitectura de 5 capas del equipo:

| Capa (arquitectura) | Paquete `qnode` | Qué hace |
|---|---|---|
| **1 · Aplicaciones** | `application/` | Réplica HSM entre CPD y co-firmante MPC 2-de-2. Solo maneja bytes y metadatos; nunca ve claves |
| **2 · Integración y acceso mTLS** | `integration/` | Cliente ETSI 014 con mTLS, sobre C4 con cabecera autenticada (AAD), anti-replay y canal entre nodos HTTPS/mTLS con identidad verificada y revocación |
| 3 · KME | (Equipo KME) | Se consume por el contrato C2. En la demo, `mocks.InMemoryKeyProvider` aplica las reglas de un KME endurecido |
| 4–5 · Fuentes y generación | (Equipo QKD) | Sin cambios |

### Demo y tests

```bash
pip install -e . -e "./qnode[dev]"
cd qnode
python -m qnode.node.demo_capas12      # réplica, MPC y 7 ataques a la Capa 2
python -m pytest -q tests              # unitarios + contratos C1 (loopback y QKD) y C2 (memoria)
lint-imports                           # las capas solo se comunican por qnode.contracts
```

### Controles de la Capa 2 y riesgos que cierran

| Control | Dónde | Ataque bloqueado | Riesgo |
|---|---|---|---|
| Cabecera completa como AAD de AES-256-GCM, JSON canónico | `envelope_codec.py` | Cambiar key_ID, origen, destino o metadatos en tránsito → 422 | R8 |
| Anti-replay: ventana temporal y `msg_id`; se registra solo tras verificar el tag | `replay_guard.py`, `secure_channel.py` | Reenviar un sobre ya entregado → 400 | R10 |
| Canal C4 sobre TLS 1.3 con certificado de cliente obligatorio | `tls/gateway.py`, `peer_transport.py` | Conexión sin certificado o de otra CA → rechazo TLS | R11 |
| Identidad del emisor = CN del certificado; debe coincidir con `src_sae_id` y estar autorizada | `peer_api.py` | Un SAE con certificado válido firma en nombre de otro → 403 | R9 |
| El nodo de origen se deriva del SAE autenticado: `src_node` debe corresponder a `src_sae_id` | `secure_channel.py` | Un nodo autorizado declara ser otro nodo (`src_node` falso) → 403 | R9 |
| Destino (`dst_node` y `dst_sae_id`) y exactamente 1 `key_ID`, validados antes de `dec_keys` | `secure_channel.py`, `envelope_codec.py` | Sobre para otro SAE o que hace quemar claves del KME → 400 sin consumir claves | R9, R3 |
| Revocación de certificados por número de serie | `tls/gateway.py` | Certificado robado aún vigente → 403 CERT_REVOKED | — |
| Cliente ETSI 014 con mTLS y CA obligatoria (`allow_insecure_dev` explícito) | `kme_client.py` | `verify=False` por defecto | R11 |
| Una clave QKD nueva por mensaje, borrado best-effort del material (`zeroize`) | `secure_channel.py`, `crypto/aead.py` | Reutilización de clave/nonce, fuga en memoria | R4, R12 |
| Inyección diferida canal ↔ aplicación | `node/local_cluster.py` | Dependencia circular del bootstrap | R13 |

### Capa 1

- **Réplica HSM** (`application/replica/`): metadatos (nombre, tamaño, SHA-256) autenticados como AAD; el receptor verifica el hash y nunca escribe fuera de su directorio. Límite actual: 1 MiB por mensaje (trocear queda pendiente).
- **MPC** (`application/mpc/`): secret sharing aditivo n-de-n y Shamir t-de-n; motor de sesiones con shares indexadas por participante (un nodo solo puede aportar su propia share o la del receptor); `return_share` para la co-firma. OT y ledger siguen como esqueleto.

### Pendiente

- Fixtures C2 contra el simulador y contra el KME del Equipo 3 (con mTLS).
- `node/bootstrap.py` y `NodeSettings.from_env()` para el despliegue Docker; hoy el cableado está en `node/local_cluster.py`.
- Derivación híbrida QKD + ML-KEM (`HybridQkdPqcKeyDeriver`).

## 7. Capa 3 · BB84 integrado (Equipo 3, Q-Sentinel)

El algoritmo del equipo (`BB84_IBM_Qiskit.py`, su Colab y `key_BB84.json`) se ha repartido por la Capa Física
de `qnode`. Solo importa de `qnode.contracts` y de la propia capa física: `lint-imports` sigue sin violaciones.

| Pieza | Fichero | Qué hace |
|---|---|---|
| Análisis de seguridad | `physical/bb84/security.py` | Ataque colectivo de Pauli de Eve (Holevo óptimo) y cotas de clave finita de Clopper-Pearson; aborta si la cota superior del QBER supera el 8 % |
| Post-procesado | `physical/bb84/postprocessing.py` | Reconciliación Cascade (por defecto) o Hamming(7,4), verificación y amplificación de privacidad con hash de Toeplitz |
| Protocolo | `physical/bb84/protocol.py` | `run_bb84`: canal (NumPy), sifting, QBER por base, reconciliación y troceado del presupuesto secreto en claves de 256 bits |
| Qiskit / IBM | `physical/bb84/qiskit_channel.py` | Circuito de 3 qubits con el ataque de Eve: validación Statevector y ejecución en un QPU real (QBER de Bob) |
| Alg. Optimización | `physical/optimization/adaptive_controller.py` | Controlador adaptativo de bits de test: ahorra pilotos sin aceptar bloques inseguros |
| Estudio | `physical/experiments/bb84_study.py` | Todos los resultados (CSV, JSON y gráficas) en `results_bb84/` |
| Fichero de clave | `physical/kme/key_file.py` | Formato `key_BB84.json`, validado (UUID, 256 bits, huella SHA-256, estado PASS) |
| Colab | `qnode/notebooks/BB84_IBM_Colab.ipynb` | Instala el repositorio, ejecuta el estudio, se conecta a IBM y exporta una clave |

```bash
pip install -e . -e "./qnode[physical]"
python -m qnode.main --mode bb84                              # 1 lote BB84 -> ~25 claves en los KMEs
python -m qnode.main --mode bb84 --noise 0.002 --reconciler hamming
python -m qnode.main --key-file key_BB84.json                 # clave exportada desde el Colab
python -m qnode.physical.experiments.bb84_study --qiskit      # estudio completo (--hardware: QPU de IBM)
```

Cambios respecto al código original:
- **`key_demo()` generaba la clave con `seed=2026` fijo**, así que cualquiera con el código podía reproducirla (la de `key_BB84.json` se reproduce exactamente). Además no simulaba qubits ni bases. Ahora la clave sale de `run_bb84`, con QRNG y semilla de amplificación de `secrets`.
- **El KME de demostración (tokens Bearer, rutas `/bob/` fijas) se ha sustituido por nuestro `store_kme`**, que cumple el contrato C2. La autenticación del SAE es mTLS (Capa 2).
- **`ibm_hardware` ignoraba la sesión de IBM abierta en el Colab** (creaba otra con la cuenta guardada). Ahora recibe `service`.
- **La reconciliación Hamming filtra 3/7 de la clave por pasada**: solo deja presupuesto con QBER ≲ 0,5 % (su demo usaba 0,2 %). Por eso el valor por defecto es Cascade.
- El umbral de aborto pasa del 11 % asintótico al 8 % sobre la cota superior de clave finita, el criterio del equipo.
- El hardware de IBM **caracteriza** el canal con el ataque de Eve; no genera la clave. Por eso los ficheros exportados llevan `mode: DEMO_ONLY`.
