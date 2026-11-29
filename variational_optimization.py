import numpy as np
from model import partial_trace_B, herm_fun, honest_state, f_and_grad, max_violation
from scipy.optimize import minimize
from cvqnn import CVQNN


def constraints(rho, m, mu):
    """Scaled inequality constraints c <= 0 and their gradients with respect to rho."""
    W, L = m["W"], m["L"]
    eps = np.sqrt(2 * W - W * W)
    margin = 0.99
    c, G = [], []
    for ops, bound in ((m["G1"], m["n1"]), (m["G2"], m["n2"])):
        for O in ops:
            c.append(np.vdot(O, rho).real / bound - margin)
            G.append(O / bound)
    diff = partial_trace_B(rho, m) - m["tau"]
    diff = (diff + diff.conj().T) / 2
    w, V = np.linalg.eigh(diff)
    s = np.sqrt(w * w + mu * mu)
    c.append(0.5 * s.sum() / eps - margin)
    S = (V * (w / s)) @ V.conj().T
    O = m["O"]  # adjoint of the partial trace
    g = np.block(
        [[0.5 * S[i, j] * O[i][j].conj().T for j in range(4)] for i in range(4)]
    )
    G.append((g + g.conj().T) / 2 / eps)
    return np.array(c), G


def vqa_optimise(
    alpha_i, m, warm=None, layers=6, seed=0, max_outer=20, inner=250, htol=2e-5
):
    """Minimise H(Z|E) over the circuit state. Pass the previous result as `warm` to start from it."""
    D = m["D"]
    net = CVQNN((4, m["L"], 4, m["L"]), layers)
    K = [herm_fun(P, lambda w: np.sqrt(np.clip(w, 0, None))) for P in m["P"]]

    def state(th):
        psi, saved = net.forward(th)
        M = psi.reshape(D, D)
        return M, M @ M.conj().T, saved

    if warm is None:  # first point only: prepare the expected channel state
        R = herm_fun(honest_state(alpha_i, m), lambda w: np.sqrt(np.clip(w, 0, None)))

        def infidelity(th):
            M, _, saved = state(th)
            U, s, Vh = np.linalg.svd(R @ M)
            return 100 * (1 - s.sum()), net.backward((-50 * R @ U @ Vh).ravel(), saved)

        theta = np.random.default_rng(seed).normal(0, 1.0, net.n_params)
        theta = minimize(
            infidelity,
            theta,
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": 600, "ftol": 1e-14, "gtol": 1e-9, "maxcor": 100},
        ).x
        lam, pen = np.zeros(9), 10.0
    else:
        theta, lam, pen = warm["theta"], warm["lam"], warm["pen"]
    mu = 0.015 * np.sqrt(2 * m["W"] - m["W"] ** 2)
    prev, last_H, best = np.inf, None, None
    for it in range(max_outer):

        def loss(th):
            M, rho, saved = state(th)
            f, g = f_and_grad(rho, K)
            c, G = constraints(rho, m, mu)
            a = np.maximum(0, lam + pen * c)
            g = 100 * g + sum(ai * Gi for ai, Gi in zip(a, G))
            return 100 * f + np.sum(a * a - lam * lam) / (2 * pen), net.backward(
                (g @ M).ravel(), saved
            )

        theta = minimize(
            loss,
            theta,
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": inner, "ftol": 1e-12, "gtol": 1e-8, "maxcor": 100},
        ).x
        _, rho, _ = state(theta)
        c, _ = constraints(rho, m, mu)
        lam = np.maximum(0, lam + pen * c)
        H, viol = f_and_grad(rho, K, False), max_violation(rho, m)
        if viol <= 1e-10:  # exact constraints satisfied
            if best is None or H < best["H"]:
                best = dict(
                    H=H, violation=viol, theta=theta.copy(), lam=lam.copy(), pen=pen
                )
            if last_H is not None and abs(H - last_H) < htol:
                break  # early stop: no longer improving
        last_H = H
        cmax = max(c.max(), 0)
        if cmax > 0.5 * prev and cmax > 1e-3:
            pen *= 3
        prev = cmax
    if best is None:  # never feasible: report as missing
        return dict(
            H=np.nan, violation=viol, theta=theta, lam=lam, pen=pen, outer=it + 1
        )
    best["outer"] = it + 1
    return best
