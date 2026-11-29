import numpy as np
import pandas as pd
import time
from pathlib import Path
from model import model, delta_correction, h_z_given_x
from variational_optimization import vqa_optimise
from gaussian import gaussian_channel_rates


RESULTS = Path(__file__).resolve().parents[1] / "results"


def distance_sweep(alpha, alpha_i, xi, beta_ec, N):
    distances = np.arange(0, 51, 5)
    rows, previous, start = [], None, time.time()
    for dist in distances:
        t0 = time.time()
        T = 10 ** (-0.02 * dist)
        m = model(alpha, alpha_i, T, xi, N)
        r = vqa_optimise(alpha_i, m, warm=previous)
        previous = r if np.isfinite(r["H"]) else None
        D_W = delta_correction(m["W"])
        leak = 2 - beta_ec * (2 - h_z_given_x(m))
        rows.append(
            dict(
                distance_km=int(dist),
                H_vqa=r["H"],
                violation=r["violation"],
                Delta=D_W,
                leak=leak,
                skr_vqa=r["H"] - D_W - leak,
                seconds=time.time() - t0,
                **gaussian_channel_rates(alpha, alpha_i, T, xi, beta_ec),
            )
        )
        print(
            f"{dist:3d} km  H={r['H']:.5f}  violation={r['violation']:.1e}  "
            f"SKR={rows[-1]['skr_vqa']:.5f}  ({rows[-1]['seconds']:.1f} s)",
            flush=True,
        )
    print(f"total: {time.time() - start:.1f} s")
    df = pd.DataFrame(rows)
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / "vqa_fast_results.csv", index=False)
    return df
