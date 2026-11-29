import numpy as np
import pandas as pd
from gaussian import gaussian_channel_rates
import matplotlib.pyplot as plt
from pathlib import Path
from distance_sweep import distance_sweep

d, alpha, xi = 4, 0.6, 0.01
beta_ec = 0.95
p = np.full(d, 0.25)
alpha_i = alpha * np.exp(2j * np.pi * np.arange(d) / d)
N = 2

df = distance_sweep(alpha, alpha_i, xi, beta_ec, N)

fine = np.linspace(0, 50, 101)
an = pd.DataFrame(
    [
        gaussian_channel_rates(alpha, alpha_i, 10 ** (-0.02 * L), xi, beta_ec)
        for L in fine
    ]
)
pos = lambda y: np.where(np.asarray(y) > 0, y, np.nan)
fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
ax[0].semilogy(fine, pos(an.gaussian_mod), color="#444444", label="Gaussian modulation")
ax[0].semilogy(
    fine,
    pos(an.qpsk_soft),
    "--",
    color="#0072B2",
    label="QPSK with Gaussian channel (analytic)",
)
ax[0].semilogy(
    df.distance_km,
    pos(df.skr_vqa),
    "o-",
    color="#D55E00",
    label="QPSK with optimal channel (CVQNN)",
)
ax[0].set(ylabel="Key rate (bits/symbol)", title="Secret key rate")
ax[1].plot(
    fine,
    an.H_ZE_analytic,
    "--",
    color="#0072B2",
    label="QPSK with Gaussian channel (analytic)",
)
ax[1].plot(
    df.distance_km,
    df.H_vqa,
    "o-",
    color="#D55E00",
    label="QPSK with optimal channel (CVQNN) (before Δ)",
)
ax[1].plot(
    df.distance_km,
    df.H_vqa - df.Delta,
    "s:",
    color="#D55E00",
    label="QPSK with optimal channel (CVQNN) (after Δ)",
)
ax[1].set(ylabel="H(Z|E) (bits)", title="Eve's uncertainty")
for a in ax:
    a.set_xlabel("Distance (km)")
    a.grid(alpha=0.3, which="both")
    a.legend(fontsize=8)
fig.suptitle(rf"$\alpha={alpha}$, $\xi={xi}$, $\beta={beta_ec}$, cutoff $N={N}$")
fig.tight_layout()
figures = Path(__file__).resolve().parents[1] / "figures"
figures.mkdir(exist_ok=True)
fig.savefig(figures / "vqa_fast_plots.png", dpi=180)
plt.show()
