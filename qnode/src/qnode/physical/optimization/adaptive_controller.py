"""'Alg. Optimización' del diagrama (Equipo 3). Origen: controlador adaptativo de Q-Sentinel.

Controlador de pilotos (bits de test) por bloque: primero revela el 25 % del bloque como test;
solo si la cota conservadora no basta, gasta un 50 % más. Ahorra pilotos (más clave) sin
aceptar bloques inseguros. Se simula sobre un enlace con transmitancia variable y dos
episodios de QBER alto (uno por encima del umbral, otro al límite).

Reglas: dentro de cada bloque el canal es estacionario e i.i.d.; nunca combina bloques ni
consulta la verdad del simulador para decidir (solo para evaluar a posteriori).
"""
from __future__ import annotations

from typing import Any

import numpy as np

from ..bb84.security import FEC, QBER_ABORT_UPPER, binary_entropy, evaluate


def _true_qber(i: int) -> tuple[float, float]:
    if 12 <= i < 17:
        return 0.11, 0.10   # ataque / degradación: debe abortar
    if 30 <= i < 34:
        return 0.075, 0.075  # al límite del umbral
    return 0.015, 0.015


def simulate(seed: int = 42, blocks: int = 48, n: int = 200_000) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    delta = 0.01 / (blocks * 2 * 2)  # unión de cotas: 2 bases x 2 decisiones por bloque
    rows = []
    for i in range(blocks):
        transmittance = float(10 ** (-(5 + 3 * (1 + np.sin(2 * np.pi * i / blocks))) / 10))
        click = 0.2 * transmittance  # fotones individuales detectados; cuentas oscuras fuera del modelo
        qx, qz = _true_qber(i)
        ns, ks = [], []
        for size in (n // 4, n // 2):  # incremento 1: 25 %; incremento 2: +50 %
            nz, nx, _ = rng.multinomial(size, [click / 4, click / 4, 1 - click / 2])
            ns.append((nz, nx))
            ks.append((rng.binomial(nz, qz), rng.binomial(nx, qx)))
        basic = evaluate(ks[0][0], ns[0][0], ks[0][1], ns[0][1], delta)
        full = evaluate(ks[0][0] + ks[1][0], ns[0][0] + ns[1][0], ks[0][1] + ks[1][1], ns[0][1] + ns[1][1], delta)
        extra = not basic.passed
        chosen = full if extra else basic
        pilots = 3 * n // 4 if extra else n // 4
        true_rate = 1 - FEC * binary_entropy(qz) - binary_entropy(qx)
        rows.append(dict(
            block=i, T=transmittance, qx_true=qx, qz_true=qz, pilots=pilots,
            action="PASS" if chosen.passed else "HOLD", upper_x=chosen.upper_x, upper_z=chosen.upper_z,
            adaptive_rate=chosen.rate, fixed_rate=full.rate,
            adaptive_budget=chosen.rate * (n - pilots) * click / 4,
            fixed_budget=full.rate * (n - 3 * n // 4) * click / 4,
            unsafe_accept=bool(chosen.passed and (true_rate <= 0 or max(qx, qz) > QBER_ABORT_UPPER)),
            coverage=bool(chosen.upper_x >= qx and chosen.upper_z >= qz),
        ))
    return rows


def validate(seeds: range = range(42, 47), blocks: int = 48, n: int = 200_000) -> list[dict[str, Any]]:
    """Repite la simulación con varias semillas: 0 aceptaciones inseguras es el criterio de éxito."""
    out = []
    for seed in seeds:
        rows = simulate(seed, blocks, n)
        out.append(dict(
            seed=seed, blocks=len(rows), unsafe_accepts=sum(r["unsafe_accept"] for r in rows),
            coverage_failures=sum(not r["coverage"] for r in rows),
            pilot_savings=1 - sum(r["pilots"] for r in rows) / (len(rows) * 3 * n // 4),
            adaptive_budget=sum(r["adaptive_budget"] for r in rows), fixed_budget=sum(r["fixed_budget"] for r in rows),
        ))
    return out
