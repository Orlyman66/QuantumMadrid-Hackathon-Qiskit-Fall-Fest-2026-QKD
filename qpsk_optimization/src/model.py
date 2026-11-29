import numpy as np
from math import factorial
from scipy.linalg import eigh, expm
from scipy.special import roots_legendre, roots_hermite

d = 4
p = np.full(d, 0.25)


def region_operator(beta, z, L, nr=80, nt=80, rmax=10.0):
    xr, wr = roots_legendre(nr)
    r = rmax * (xr + 1) / 2
    wr = wr * rmax / 2
    xt, wt = roots_legendre(nt)
    t = z * np.pi / 2 + xt * np.pi / 4
    wt = wt * np.pi / 4
    K = r[:, None] * np.exp(1j * t)[None, :] - beta
    w = (r * wr)[:, None] * wt[None, :] * np.exp(-abs(K) ** 2) / np.pi
    v = np.stack([K**m / np.sqrt(factorial(m)) for m in range(L)])
    return np.einsum("mab,nab,ab->mn", v, v.conj(), w)


def model(alpha, alpha_i, T, xi, N, d=4):
    L = N + 1  # photon numbers 0..N INCLUSIVE
    D = d * L
    p = np.full(d, 0.25)
    beta = np.sqrt(T) * alpha_i
    delta = T * xi
    n1, n2 = delta / 2, delta * (1 + delta) / 2
    W = (n2 - n1) / (N * (N + 1))
    a = np.diag(np.sqrt(np.arange(1, 40)), 1)
    Dm = [expm(b * a.T - np.conj(b) * a) for b in beta]
    O = [[(Dm[j].conj().T @ Dm[i])[:L, :L] for j in range(d)] for i in range(d)]
    tau = np.array(
        [
            [
                0.25 * np.exp(-(alpha**2) + np.conj(alpha_i[j]) * alpha_i[i])
                for j in range(d)
            ]
            for i in range(d)
        ]
    )
    P = []
    for z in range(d):
        M = np.zeros((D, D), complex)
        for i in range(d):
            M[i * L : (i + 1) * L, i * L : (i + 1) * L] = region_operator(beta[i], z, L)
        P.append((M + M.conj().T) / 2)
    # one moment observable PER SIGNAL STATE i
    G1, G2 = [], []
    for i in range(d):
        for G, power in ((G1, 1), (G2, 2)):
            g = np.zeros(D)
            g[i * L : (i + 1) * L] = np.arange(L) ** power / p[i]
            G.append(np.diag(g))
    return dict(
        T=T,
        xi=xi,
        N=N,
        L=L,
        D=D,
        beta=beta,
        delta=delta,
        n1=n1,
        n2=n2,
        W=W,
        O=O,
        tau=tau,
        P=P,
        G1=G1,
        G2=G2,
    )


def honest_state(alpha_i, m, d=4, nq=24):
    """Projected state of the lossy + excess-noise Gaussian channel (always feasible)."""
    L, D, beta, T = m["L"], m["D"], m["beta"], m["T"]
    x, w = roots_hermite(nq)
    s = np.sqrt(m["delta"] / 2)
    eps = (s * (x[:, None] + 1j * x[None, :])).ravel()
    wt = np.outer(w, w).ravel() / np.pi
    base = np.stack(
        [np.exp(-abs(eps) ** 2 / 2) * eps**k / np.sqrt(factorial(k)) for k in range(L)]
    )
    kets = [base * np.exp(-2j * np.imag(b * eps.conj())) for b in beta]
    rho = np.zeros((D, D), complex)
    e = -np.sqrt(1 - T) * alpha_i  # Eve's coherent states from pure loss
    for i in range(d):
        for j in range(d):
            ov = np.exp(-abs(e[i]) ** 2 / 2 - abs(e[j]) ** 2 / 2 + np.conj(e[j]) * e[i])
            rho[i * L : (i + 1) * L, j * L : (j + 1) * L] = (
                0.25 * ov * (kets[i] * wt) @ kets[j].conj().T
            )
    return (rho + rho.conj().T) / 2


def partial_trace_B(rho, m, d=4):
    L = m["L"]
    return np.array(
        [
            [
                np.sum(rho[i * L : (i + 1) * L, j * L : (j + 1) * L] * m["O"][i][j].T)
                for j in range(d)
            ]
            for i in range(d)
        ]
    )


def max_violation(rho, m):
    W = m["W"]
    tr = np.trace(rho).real
    v = [
        1 - W - tr,
        tr - 1,
        0.5 * np.linalg.norm(partial_trace_B(rho, m) - m["tau"], "nuc")
        - np.sqrt(2 * W - W * W),
    ]
    v += [np.trace(rho @ G).real - m["n1"] for G in m["G1"]]
    v += [np.trace(rho @ G).real - m["n2"] for G in m["G2"]]
    return max(0.0, max(v))


def herm_fun(A, f):
    w, V = eigh(A)
    return (V * f(w)) @ V.conj().T


def entropy(A):
    w = np.linalg.eigvalsh(A)
    w = w[w > 1e-16]
    return float(-np.sum(w * np.log2(w)))


EPS = 1e-5


def f_and_grad(rho, K, grad=True):
    D = len(rho)
    r = (1 - EPS) * rho + EPS * np.eye(D) / D
    S = [k @ r @ k for k in K]
    val = sum(entropy(s) for s in S) - entropy(r)
    if not grad:
        return val
    lg = lambda A: herm_fun(A, lambda w: np.log2(np.maximum(w, 1e-16)))
    g = lg(r) - sum(k @ lg(s) @ k for k, s in zip(K, S))
    return val, (g + g.conj().T) / 2


def delta_correction(W):
    e = np.sqrt(2 * W - W * W)
    q = e / (1 + e)
    return e * np.log2(d) + (1 + e) * (-q * np.log2(q) - (1 - q) * np.log2(1 - q))


def h_z_given_x(m):
    """Error-correction leakage from the OBSERVED (full, untruncated) channel statistics."""
    v = 1 + m["delta"] / 2
    H = 0.0
    for i in range(d):
        q = []
        for z in range(d):
            # complex Gaussian centred on beta_i with E|zeta-beta|^2 = v
            q.append(region_operator(m["beta"][i] / np.sqrt(v), z, 1)[0, 0].real)
        q = np.array(q)
        H += p[i] * -np.sum(q * np.log2(q))
    return H
