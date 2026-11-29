"""Draws the CVQNN circuit (same gate order as the CVQNN class). Needs only matplotlib."""
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle

LAYERS, N = 6, 2                      # match the values used in the optimisation
MODES = [("A", "Alice symbol", 4), ("B", "Bob level", N + 1),
         ("A'", "purification", 4), ("B'", "purification", N + 1)]
PAIRS = [(0, 1), (2, 3), (1, 2), (0, 3), (0, 2), (1, 3)]
COLORS = {"BS": "#9ecae1", "R": "#d9d9d9", "S": "#a1d99b", "D": "#fdbe85", "K": "#d4b9da"}

def layer_columns():
    """One layer as a list of columns; each column holds (gate, modes, label)."""
    count = {}
    def gate(kind, *modes):
        count[kind] = count.get(kind, 0) + 1
        return (kind, modes, rf"${kind}_{{{count[kind]}}}$" if kind == "BS" else rf"${kind}$")
    def interferometer():
        cols = [[gate("BS", *PAIRS[0]), gate("BS", *PAIRS[1])]]       # these two act in parallel
        cols += [[gate("BS", *p)] for p in PAIRS[2:]]
        return cols + [[gate("R", m) for m in range(4)]]
    cols = interferometer()
    cols += [[gate("S", m) for m in range(4)]]
    cols += interferometer()
    cols += [[gate("D", m) for m in range(4)]]
    cols += [[gate("K", m) for m in range(4)]]
    return cols

def y(mode):                          # mode 0 at the top
    return 3 - mode

def box(ax, x, yc, w, h, color, text, size=11):
    ax.add_patch(FancyBboxPatch((x - w/2, yc - h/2), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=color, ec="black", lw=1, zorder=3))
    ax.text(x, yc, text, ha="center", va="center", fontsize=size, zorder=4)

def wires(ax, x0, x1, vacuum=True):
    for m, (name, role, cut) in enumerate(MODES):
        ax.plot([x0, x1], [y(m), y(m)], color="black", lw=1, zorder=1)
        ax.text(x0 - 0.15, y(m) + 0.11, rf"${name}$: $|0\rangle$" if vacuum else rf"${name}$", ha="right", va="center", fontsize=12)
        ax.text(x0 - 0.15, y(m) - 0.22, f"{role}, cutoff {cut}", ha="right", va="center",
                fontsize=8, color="#555555")

def trace_out(ax, x):
    for m in (0, 1):
        ax.text(x + 0.15, y(m), rf"keep ${MODES[m][0]}$", va="center", fontsize=10)
    for m in (2, 3):
        ax.text(x + 0.15, y(m), "trace out", va="center", fontsize=10)
    ax.text(x + 1.35, 2.5, r"$\rho_{AB}(\theta)$", va="center", fontsize=14)
    ax.plot([x + 1.1, x + 1.2, x + 1.2, x + 1.1], [3.2, 3.2, 1.8, 1.8], color="black", lw=1)

def draw():
    fig, (top, bot) = plt.subplots(2, 1, figsize=(16, 9), gridspec_kw={"height_ratios": [1, 1.25]})

    # (a) the whole circuit
    end = 1.5*LAYERS + 0.2
    wires(top, 0, end)
    for k in range(LAYERS):
        box(top, 0.85 + 1.5*k, 1.5, 1.1, 3.6, "#f2f2f2", f"Layer {k+1}\n" + rf"$\theta^{{({k+1})}}$")
    trace_out(top, end)
    top.set(xlim=(-2.2, end + 2.6), ylim=(-0.6, 3.8))
    top.set_title(f"(a) Full circuit: {LAYERS} layers", loc="left", fontsize=13)

    # (b) one layer in detail
    cols = layer_columns(); x, xs = 0.6, []
    for i in range(len(cols)):
        xs.append(x); x += 0.95
    end = xs[-1] + 0.6
    wires(bot, 0, end, vacuum=False)
    for xc, col in zip(xs, cols):
        for kind, modes, label in col:
            if kind == "BS":
                i, j = modes
                bot.plot([xc, xc], [y(i), y(j)], color="#3182bd", lw=2.2, zorder=2)
                for m in modes:
                    bot.add_patch(Circle((xc, y(m)), 0.09, fc="#3182bd", ec="black", zorder=3))
                # label between the first two wires of the span, away from the dots
                bot.text(xc + 0.07, y(i) - 0.5, label, ha="left", va="center", fontsize=10, zorder=4,
                         bbox=dict(fc=COLORS["BS"], ec="none", pad=1.5))
            else:
                box(bot, xc, y(modes[0]), 0.6, 0.5, COLORS[kind], label)
    for first, last, name in [(0, 5, "Interferometer 1"), (6, 6, "Squeezing"), (7, 12, "Interferometer 2"),
                              (13, 13, "Displace"), (14, 14, "Kerr")]:
        a, b = xs[first] - 0.36, xs[last] + 0.36
        bot.plot([a, a, b, b], [3.45, 3.6, 3.6, 3.45], color="black", lw=1)
        bot.text((a + b)/2, 3.75, name, ha="center", va="bottom", fontsize=10)
    bot.set(xlim=(-2.2, end + 0.2), ylim=(-1.25, 4.2))
    bot.set_title("(b) Structure of one layer", loc="left", fontsize=13)

    key = (r"$BS(z)=e^{z a^\dagger b - z^* a b^\dagger}$     $R(\phi)=e^{i\phi \hat n}$     "
           r"$S(z)=e^{(z a^2 - z^* a^{\dagger 2})/2}$     $D(z)=e^{z a^\dagger - z^* a}$     "
           r"$K(\kappa)=e^{i\kappa \hat n^2}$")
    per_layer = sum(2 if kind in ("BS", "S", "D") else 1 for col in cols for kind, _, _ in col)
    bot.text((end - 2.2)/2, -0.75, key, ha="center", fontsize=11)
    bot.text((end - 2.2)/2, -1.15, rf"Each gate has its own parameters (complex $z$ counts as 2): "
             f"{per_layer} per layer, {per_layer*LAYERS} in total", ha="center", fontsize=10)
    for ax in (top, bot):
        ax.axis("off")
    fig.tight_layout()
    return fig, per_layer*LAYERS

if __name__ == "__main__":
    fig, total = draw()
    out = Path(__file__).resolve().parents[1] / "figures"
    out.mkdir(exist_ok=True)
    fig.savefig(out / "cvqnn_circuit.png", dpi=200, bbox_inches="tight")
    fig.savefig(out / "cvqnn_circuit.pdf", bbox_inches="tight")
    print("saved cvqnn_circuit.png and cvqnn_circuit.pdf; parameters:", total)
    plt.show()
