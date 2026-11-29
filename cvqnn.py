import numpy as np


def destroy(c):
    return np.diag(np.sqrt(np.arange(1, c)), 1).astype(complex)


class CVQNN:
    """Layers: interferometer, squeezing, interferometer, displacement, Kerr.
    Modes: A (Alice symbol), B (Bob level), A', B' (purification)."""

    def __init__(self, dims, layers):
        self.dims = tuple(dims)
        full = int(np.prod(dims))
        M = len(dims)
        index = np.arange(full).reshape(dims)
        self.ops, groups, self.n_params = [], {}, 0

        def dense(modes, gens):  # gate diagonalised numerically
            order = list(modes) + [m for m in range(M) if m not in modes]
            idx = index.transpose(order).ravel()
            g = len(gens[0])
            grp = groups.setdefault(g, [[], []])
            self.ops.append(("dense", g, len(grp[0]), idx))
            grp[0].append(gens)
            grp[1].append(np.arange(self.n_params, self.n_params + len(gens)))
            self.n_params += len(gens)

        def diagonal(mode, power):  # rotation (power 1) or Kerr (power 2)
            shape = [1] * M
            shape[mode] = dims[mode]
            d = np.broadcast_to(
                (np.arange(dims[mode]) ** power).reshape(shape), dims
            ).ravel()
            if not self.ops or self.ops[-1][0] != "diag":
                self.ops.append(["diag", [], []])  # neighbouring phases are merged
            self.ops[-1][1].append(self.n_params)
            self.ops[-1][2].append(d)
            self.n_params += 1

        def interferometer():
            for i, j in [(0, 1), (2, 3), (1, 2), (0, 3), (0, 2), (1, 3)]:
                a = np.kron(destroy(dims[i]), np.eye(dims[j]))
                b = np.kron(np.eye(dims[i]), destroy(dims[j]))
                X = a.conj().T @ b
                Y = X.conj().T
                dense((i, j), [X - Y, 1j * (X + Y)])  # beamsplitter
            for m in range(M):
                diagonal(m, 1)

        for _ in range(layers):
            interferometer()
            for m in range(M):  # squeezing
                A = destroy(dims[m]) @ destroy(dims[m])
                dense((m,), [(A - A.conj().T) / 2, 1j * (A + A.conj().T) / 2])
            interferometer()
            for m in range(M):  # displacement
                a = destroy(dims[m])
                dense((m,), [a.conj().T - a, 1j * (a.conj().T + a)])
            for m in range(M):
                diagonal(m, 2)  # Kerr

        self.groups = {g: (np.array(a), np.array(b)) for g, (a, b) in groups.items()}
        self.ops = [
            ("diag", np.array(o[1]), np.array(o[2])) if o[0] == "diag" else o
            for o in self.ops
        ]

    def forward(self, theta):
        eig = {}
        for g, (gens, ids) in self.groups.items():  # all gates of one size at once
            lam, V = np.linalg.eigh(1j * np.einsum("nk,nkab->nab", theta[ids], gens))
            eig[g] = (lam, V, np.exp(-1j * lam), V.conj().transpose(0, 2, 1))
        psi = np.zeros(int(np.prod(self.dims)), complex)
        psi[0] = 1.0
        tape = []
        for op in self.ops:
            if op[0] == "diag":
                ph = np.exp(1j * (theta[op[1]] @ op[2]))
                psi = psi * ph
                tape.append((psi.copy(), ph))
            else:
                _, g, n, idx = op
                _, V, e, Vh = eig[g]
                y = Vh[n] @ psi[idx].reshape(g, -1)
                psi[idx] = (V[n] @ (e[n][:, None] * y)).ravel()
                tape.append(y)
        return psi, (tape, eig)

    def backward(self, costate, saved):
        """costate = dL/dpsi*  ->  exact gradient of the real loss L."""
        tape, eig = saved
        c = costate.ravel().copy()
        grad = np.zeros(self.n_params)
        E = {g: np.empty((len(v[0]), g, g), complex) for g, v in self.groups.items()}
        for op, t in zip(self.ops[::-1], tape[::-1]):
            if op[0] == "diag":
                after, ph = t
                grad[op[1]] = -2 * (op[2] @ (c.conj() * after).imag)
                c = c * ph.conj()
            else:
                _, g, n, idx = op
                _, V, e, Vh = eig[g]
                C = Vh[n] @ c[idx].reshape(g, -1)
                E[g][n] = C @ t.conj().T
                c[idx] = (V[n] @ (e[n].conj()[:, None] * C)).ravel()
        for g, (gens, ids) in self.groups.items():
            lam, V, e, _ = eig[g]
            mu = -1j * lam
            dm = mu[:, :, None] - mu[:, None, :]
            close = np.abs(dm) < 1e-9
            Phi = np.where(
                close,
                e[:, :, None],
                (e[:, :, None] - e[:, None, :]) / np.where(close, 1, dm),
            )
            Q = V.conj() @ (Phi * E[g].conj()) @ V.transpose(0, 2, 1)
            grad[ids] = 2 * np.real(np.einsum("nab,nkab->nk", Q, gens))
        return grad
