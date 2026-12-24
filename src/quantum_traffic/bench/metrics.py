"""Métricas del banco de pruebas a partir de los costes y violaciones de cada lectura."""

from __future__ import annotations

import math

import numpy as np


def tts(t_run: float, p: float, target: float = 0.99) -> float:
    """Time-to-solution: tiempo esperado para acertar con probabilidad ``target`` repitiendo lecturas
    independientes de duración ``t_run`` que aciertan con probabilidad ``p``. ``inf`` si p = 0."""
    if p <= 0:
        return math.inf
    if p >= target:
        return t_run
    return t_run * math.log(1 - target) / math.log(1 - p)


def at_target(costs: np.ndarray, target: float) -> np.ndarray:
    return costs <= target + 1e-9 * max(1.0, abs(target)) + 1e-6


def summarize(costs, violations, best_known: float, t_per_read: float) -> dict:
    """Resumen de un lote de lecturas frente a la mejor solución conocida.

    ``p_opt``: fracción de lecturas factibles con el coste de la mejor conocida. ``p_1pct``: ídem a menos
    del 1 %. Los TTS usan ``t_per_read`` (tiempo de reloj por lectura, o de QPU si se indica así).
    """
    costs, viol = np.asarray(costs, float), np.asarray(violations)
    feas = viol == 0
    fc = costs[feas]
    p_opt = float(np.mean(feas & at_target(costs, best_known)))
    p_1 = float(np.mean(feas & at_target(costs, 1.01 * best_known)))
    out = {
        "reads": len(costs),
        "frac_feasible": float(feas.mean()),
        "p_opt": p_opt,
        "p_1pct": p_1,
        "best_cost": float(fc.min()) if len(fc) else None,
        "best_ratio": float(fc.min() / best_known) if len(fc) else None,
        "mean_ratio_feasible": float(fc.mean() / best_known) if len(fc) else None,
        "median_ratio_feasible": float(np.median(fc) / best_known) if len(fc) else None,
        "t_per_read_s": t_per_read,
        "tts99_opt_s": tts(t_per_read, p_opt),
        "tts99_1pct_s": tts(t_per_read, p_1),
    }
    return out
