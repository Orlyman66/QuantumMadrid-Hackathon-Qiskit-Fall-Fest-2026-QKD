# Variational CV quantum circuit for QPSK continuous-variable QKD

Estimates the asymptotic secret key rate of discrete-modulated (QPSK) continuous-variable quantum key distribution. A continuous-variable quantum neural network (CVQNN), **simulated classically**, searches for the state compatible with the channel statistics that minimises Eve's uncertainty H(Z|E). The result is compared with analytic Gaussian-channel formulas.

![Key rate and Eve's uncertainty versus distance](figures/vqa_fast_plots.png)

## Method

1. **Channel.** Fibre loss of 0.2 dB/km, excess noise ξ referred to the channel input, heterodyne detection.
2. **Finite-dimensional problem.** Bob's space is truncated to displaced Fock levels 0 to N. The constraints follow Eq. (65) of Upadhyaya et al. [1]: trace, Alice's marginal, and the first and second photon-number moments for each signal. The truncation penalty Δ(W) is subtracted.
3. **Variational loop.**
   - The circuit prepares a pure state on four modes. Tracing out two purifying modes gives ρ_AB(θ).
   - H(Z|E) and the constraints are computed from ρ_AB(θ).
   - L-BFGS inside an augmented Lagrangian updates θ, using exact gradients.
   - Each distance starts from the previous solution.
4. **Key rate.** `SKR = H(Z|E) − Δ(W) − leak`, with `leak = H(Z) − β·I(X;Z)` for hard (sector) decoding.

## Circuit

![CVQNN circuit](figures/cvqnn_circuit.png)

Each layer is: interferometer, squeezing, interferometer, displacement, Kerr, following the architecture of Killoran et al. [3]. With 6 layers there are 312 parameters.

| Mode | Role | Cutoff |
|---|---|---|
| A | Alice's symbol | 4 |
| B | Bob's level | N+1 = 3 |
| A′ | Purification | 4 |
| B′ | Purification | 3 |

The implementation is written in NumPy and does not use Strawberry Fields. Gates are exponentials of truncated generators, so they are unitary within the small Fock space and differ from physical optical gates.

## Repository structure

```
├── src/
│   ├── cvqnn.py                     # circuit simulation and gradients
│   ├── model.py                     # channel, constraints, entropy, Δ(W)
│   ├── variational_optimization.py  # constrained variational optimisation
│   ├── gaussian.py                  # analytic reference formulas
│   ├── distance_sweep.py            # runs 0–50 km and saves the CSV
│   ├── plots.py                     # main script: sweep and figure
│   └── draw_cvqnn.py                # circuit diagram
├── figures/                         # generated figures
├── results/                         # generated data
└── requirements.txt
```

## Installation

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

Run from the repository root:

```bash
python src/plots.py          # optimisation, results/*.csv and the main figure
python src/draw_cvqnn.py     # circuit figure (PNG and PDF)
```

The sweep took about 1 minute on the test machine (Python 3.13, NumPy 2.5, SciPy 1.18). Setting `OMP_NUM_THREADS=1` is recommended, since the matrices are small.

## Parameters

| Parameter | Value | Where |
|---|---|---|
| Coherent-state amplitude α | 0.6 | `plots.py` |
| Excess noise ξ | 0.01 | `plots.py` |
| Reconciliation efficiency β | 0.95 | `plots.py` |
| Photon cutoff N | 2 | `plots.py` |
| Layers | 6 | `vqa_optimise` |
| Constraint margin | 0.99 | `constraints` |
| Inner iterations / stopping tolerance | 250 / 2e-5 | `vqa_optimise` |

If you change the number of layers or N, update `LAYERS` and `N` in `draw_cvqnn.py`.

## Results

Key rates in bits per symbol.

| Distance (km) | Gaussian modulation | QPSK analytic | QPSK CVQNN |
|---:|---:|---:|---:|
| 0 | 0.357 | 0.058 | 0.151 |
| 10 | 0.165 | 0.0014 | 0.062 |
| 25 | 0.069 | negative | 0.018 |
| 50 | 0.019 | negative | 0.0025 |

How to read the curves:

- **Gaussian modulation:** a different protocol with the same modulation variance, shown as a reference.
- **QPSK with Gaussian channel (analytic):** the bound of Denys, Brown and Leverrier [2] with soft decoding, using the exact QPSK mutual information.
- **QPSK with optimal channel (CVQNN):** "optimal" means optimal for the eavesdropper, that is, the state found that minimises H(Z|E) under the constraints. It uses hard decoding.

The two QPSK curves use different constraints and decoding, so the gap between them is not due to the optimiser alone.

## Validation

During development, the results were compared with a convex (Frank-Wolfe + SDP) solver for the same problem, which is not included here. With the settings above, H(Z|E) was between 0.0007 bits below and 0.0004 bits above the convex solver's best feasible value. The negative difference is at 15 km, where the convex solver was least accurate.

The optimiser is sensitive to its stopping settings: looser tolerances overstated the key rate at 50 km by a factor of about 2.5 in one run. Check new settings against a reference or several random seeds (`seed` in `vqa_optimise`).

## Limitations

- A variational minimum approaches the true minimum from above, so the CVQNN key rates are **estimates that can be optimistic**, not certified lower bounds.
- Only **N = 2** works reliably.
- The analysis is asymptotic: no finite-size effects.
- α is fixed and not optimised per distance.
- Data come from a simulated channel. No quantum hardware is used and no quantum advantage is claimed.

## References

1. T. Upadhyaya, T. van Himbeeck, J. Lin, N. Lütkenhaus, [Dimension reduction in quantum key distribution for continuous- and discrete-variable protocols](https://arxiv.org/abs/2101.05799).
2. A. Denys, P. Brown, A. Leverrier, [Explicit asymptotic secret key rate of continuous-variable quantum key distribution with an arbitrary modulation](https://arxiv.org/abs/2103.13945).
3. N. Killoran et al., [Continuous-variable quantum neural networks](https://arxiv.org/abs/1806.06871).
