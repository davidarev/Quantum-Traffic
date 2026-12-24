"""Bloque C: comparación justa a igual presupuesto de reloj (solo CPU; sin QPU ni solver híbrido).

Para cada N, presupuesto de reloj y método «anytime» (greedy_ils, sa_assign, sa_qubo, tabu_qubo, cpsat8,
cpsat1) y cada réplica, guarda la mejor solución factible hallada dentro del presupuesto y la curva «mejor
coste vs tiempo». Reglas de medida y de cada método: ``quantum_traffic.bench.budget``.

Salidas (reanudable: una celda ya guardada no se recalcula):
  <out>/equal_time/<instancia>/<metodo>-b<presupuesto>-s<réplica>.json   una celda (con la curva)
  <out>/equal_time.csv                                                     una fila por celda y réplica
  <out>/equal_time_summary.csv                                             agregado N × presupuesto × método
con <out> = results/bench por defecto. La mejor conocida se lee de results/bench/references.json (no se
modifica nunca; si una ejecución la mejora, se avisa al final).

Orden: presupuestos ascendentes (todas las N y métodos con 0,1 s, luego 1 s, …): una ejecución parcial ya
es útil. Lanzar con la máquina libre (el reloj es la métrica).

Uso:  uv run --extra bench python scripts/11_mismo_tiempo.py [--sizes 20 50 ...] [--budgets 0.1 1 ...]
          [--methods greedy_ils ...] [--seeds 5] [--out DIR] [--summary-only]
"""

from __future__ import annotations

import os

# Un hilo para NumPy/BLAS en los métodos monohilo (CP-SAT fija sus workers aparte). Antes de importar numpy.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import csv
import json
import time
from pathlib import Path

from quantum_traffic.bench.budget import (
    CSV_FIELDS,
    METHODS,
    budget_tag,
    cell_path,
    csv_row,
    run_cell,
    summarize_cells,
)
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.runs import BENCH

SIZES = (20, 50, 100, 200, 500, 1000)
BUDGETS = (0.1, 1.0, 10.0, 60.0)
# sobrecoste por celda no recortable (preprocesado que excede presupuestos pequeños), para la estimación
OVERHEAD_S = {20: 0.01, 50: 0.02, 100: 0.05, 200: 0.1, 500: 0.3, 1000: 0.6}


def estimate(sizes, budgets, methods, seeds, out: Path, names: dict) -> tuple[float, float, int]:
    """(máximo total, máximo de lo que falta, celdas ya guardadas), sin contar la parada temprana."""
    total = todo = 0.0
    done = 0
    for b in budgets:
        for n in sizes:
            for m in methods:
                for r in range(seeds):
                    t = b + OVERHEAD_S.get(n, 0.5)
                    total += t
                    if cell_path(out, names[n], m, b, r).exists():
                        done += 1
                    else:
                        todo += t
    return total, todo, done


def fmt(x, spec: str) -> str:
    width = int("".join(ch for ch in spec.split(".")[0] if ch.isdigit()) or 0)
    return "—".rjust(width) if x is None else format(x, spec)


def load_cells(out: Path) -> list[dict]:
    d = out / "equal_time"
    return [json.loads(p.read_text()) for p in sorted(d.glob("*/*.json"))] if d.exists() else []


def write_outputs(out: Path) -> None:
    cells = load_cells(out)
    if not cells:
        print("sin celdas guardadas")
        return
    cells.sort(key=lambda c: (c["budget_s"], c["n"], METHODS.index(c["method"]), c["replica"]))
    with open(out / "equal_time.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(CSV_FIELDS))
        w.writeheader()
        w.writerows(csv_row(c) for c in cells)
    rows = summarize_cells(cells)
    with open(out / "equal_time_summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\n{len(cells)} celdas → equal_time.csv y equal_time_summary.csv en {out.name}/")
    print(
        "ratio = mejor coste factible en plazo / mejor conocida (mediana [mín, máx] sobre réplicas); "
        "«=mejor»: fracción de réplicas que la alcanzan"
    )
    last = None
    for r in rows:
        if (r["budget_s"], r["n"]) != last:
            last = (r["budget_s"], r["n"])
            print(f"\n== N = {r['n']}, presupuesto {budget_tag(r['budget_s'])} s")
            print(
                f"   {'método':11s} {'semillas':>8s} {'en plazo':>8s} {'mediana':>8s} {'mín':>8s} "
                f"{'máx':>8s} {'=mejor':>7s} {'t→mejor':>8s} {'exceso':>7s}"
            )
        print(
            f"   {r['method']:11s} {r['seeds']:8d} {r['found']:8d} {fmt(r['ratio_median'], '8.4f')} "
            f"{fmt(r['ratio_min'], '8.4f')} {fmt(r['ratio_max'], '8.4f')} "
            f"{r['frac_best_known']:7.2f} {fmt(r['time_to_best_median'], '8.3f')} "
            f"{r['overrun_max']:7.3f}"
        )
    better = [c for c in cells if c.get("improves_best_known")]
    if better:
        print(
            "\nAVISO: ejecuciones que MEJORAN la mejor conocida de references.json (no se ha tocado):"
        )
        for c in better:
            print(
                f"   {c['instance']} {c['method']} {budget_tag(c['budget_s'])} s réplica "
                f"{c['replica']}: {c['best_cost']:.4f} < {c['best_known']:.4f}"
            )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sizes", nargs="+", type=int, default=list(SIZES))
    ap.add_argument("--budgets", nargs="+", type=float, default=list(BUDGETS))
    ap.add_argument("--methods", nargs="+", default=list(METHODS), choices=METHODS)
    ap.add_argument("--seeds", type=int, default=5, help="réplicas por celda")
    ap.add_argument(
        "--out",
        type=Path,
        default=BENCH,
        help="directorio de salida (por defecto results/bench)",
    )
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()
    out = a.out
    if not a.summary_only:
        refs = json.loads((BENCH / "references.json").read_text())
        names = {n: f"madrid_n{n}_k3" for n in a.sizes}
        missing = [nm for nm in names.values() if nm not in refs]
        if missing:
            raise SystemExit(f"sin mejor conocida en references.json: {missing}")
        budgets = sorted(a.budgets)
        total, todo, done = estimate(a.sizes, budgets, a.methods, a.seeds, out, names)
        n_cells = len(budgets) * len(a.sizes) * len(a.methods) * a.seeds
        print(
            f"{n_cells} celdas ({done} ya guardadas). Tiempo máximo estimado: total "
            f"{total / 3600:.2f} h ({total / 60:.0f} min), pendiente {todo / 3600:.2f} h "
            f"({todo / 60:.0f} min), sin contar la parada temprana en N ≤ 50.",
            flush=True,
        )
        insts: dict[int, Instance] = {}
        t_start = time.perf_counter()
        for b in budgets:
            print(f"\n[presupuesto {budget_tag(b)} s]", flush=True)
            for n in a.sizes:
                inst = insts.setdefault(n, Instance.load(n))
                ref = refs[inst.name]
                for m in a.methods:
                    for r in range(a.seeds):
                        c = run_cell(inst, m, b, r, ref, out, verbose=False)
                        print(
                            f"  {inst.name:15s} {m:10s} r{r}: ratio {fmt(c['ratio'], '.4f'):>7s} "
                            f"wall {c['wall_s']:7.3f} s"
                            + (" (parada temprana)" if c["stopped_early"] else "")
                            + ("" if c["found"] else " SIN SOLUCIÓN EN PLAZO"),
                            flush=True,
                        )
        print(f"\ntiempo de esta ejecución: {(time.perf_counter() - t_start) / 60:.1f} min")
    write_outputs(out)


if __name__ == "__main__":
    main()
