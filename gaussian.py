import numpy as np
from cvqnn import destroy
from math import factorial
from model import model, h_z_given_x
from scipy.special import roots_hermite


def g_entropy(x):
    return 0.0 if x < 1e-14 else (x + 1) * np.log2(x + 1) - x * np.log2(x)


def holevo(V, Wb, Z):
    Delta = V**2 + Wb**2 - 2 * Z**2
    det = (V * Wb - Z**2) ** 2
    root = np.sqrt(max(0.0, Delta**2 - 4 * det))
    nu1, nu2 = np.sqrt((Delta + root) / 2), np.sqrt((Delta - root) / 2)
    nu3 = V - Z**2 / (Wb + 1)
    return sum(s * g_entropy((nu - 1) / 2) for s, nu in ((1, nu1), (1, nu2), (-1, nu3)))


def modulation_terms(alpha, alpha_i, cutoff=40):
    """C1 = Tr(tau^1/2 a tau^1/2 a†) and w of Eq. (12) for QPSK."""
    a = destroy(cutoff)
    n = np.arange(cutoff)
    fact = np.array([float(factorial(k)) for k in n])
    kets = [np.exp(-(alpha**2) / 2) * x**n / np.sqrt(fact) for x in alpha_i]
    tau = sum(np.outer(k, k.conj()) for k in kets) / 4
    lam, U = np.linalg.eigh(tau)
    keep = lam > 1e-11
    lam, U = lam[keep], U[:, keep]
    s = (U * np.sqrt(lam)) @ U.conj().T
    si = (U / np.sqrt(lam)) @ U.conj().T
    at = s @ a @ si
    C1 = np.trace(s @ a @ s @ a.conj().T).real
    w = np.mean(
        [np.vdot(at @ k, at @ k).real - abs(np.vdot(k, at @ k)) ** 2 for k in kets]
    )
    return C1, w


def mutual_info_qpsk_soft(alpha_i, T, xi, nq=60):
    """Exact I(X;Y) for QPSK with continuous heterodyne outcomes."""
    x, wq = roots_hermite(nq)
    v = 1 + T * xi / 2
    noise = np.sqrt(v) * (x[:, None] + 1j * x[None, :])
    wt = np.outer(wq, wq) / np.pi
    means = np.sqrt(T) * alpha_i
    y = means[0] + noise  # by symmetry, send symbol 0
    ratios = sum(np.exp(-(abs(y - mk) ** 2 - abs(noise) ** 2) / v) for mk in means)
    return float(2 - np.sum(wt * np.log2(ratios)))


def gaussian_channel_rates(alpha, alpha_i, T, xi, beta=0.95):
    n = alpha**2
    VA = 2 * n
    V, Wb = 1 + VA, 1 + T * VA + T * xi
    I_gauss = np.log2(1 + T * VA / (2 + T * xi))
    chi_G = holevo(V, Wb, 2 * np.sqrt(T) * np.sqrt(n * n + n))
    C1, w_mod = modulation_terms(alpha, alpha_i)
    Zstar = 2 * np.sqrt(T) * C1 - 2 * np.sqrt(T * xi / 2 * w_mod)
    chi_Q = holevo(V, Wb, Zstar)
    m = model(alpha, alpha_i, T, xi, 2)
    I_hard = 2 - h_z_given_x(m)
    return {
        "gaussian_mod": beta * I_gauss - chi_G,
        "qpsk_paper": beta * I_gauss - chi_Q,  # paper's I(X;Y) expression
        "qpsk_soft": beta * mutual_info_qpsk_soft(alpha_i, T, xi)
        - chi_Q,  # exact QPSK I(X;Y)
        "qpsk_hard": beta * I_hard - chi_Q,  # same decoding as Eq. (65) curves
        "H_ZE_analytic": 2 - chi_Q,
    }
