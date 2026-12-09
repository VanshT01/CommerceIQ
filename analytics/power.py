"""Power / sample-size calculation for a HYPOTHETICAL retention experiment (no plotting deps)."""
from __future__ import annotations

import numpy as np
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize


def sample_size_two_proportions(baseline: float, relative_lift: float, alpha: float = 0.05, power: float = 0.8,
                                ratio: float = 1.0) -> dict:
    """Per-arm sample size for a HYPOTHETICAL two-arm test on a conversion-type metric."""
    if not 0 < baseline < 1 or relative_lift <= -1:
        raise ValueError("baseline must be in (0,1) and lift > -100%")
    target = baseline * (1 + relative_lift)
    if not 0 < target < 1:
        raise ValueError("baseline * (1 + lift) must be in (0,1)")
    es = proportion_effectsize(target, baseline)
    n1 = NormalIndPower().solve_power(effect_size=es, alpha=alpha, power=power, ratio=ratio, alternative="two-sided")
    return {"baseline": baseline, "target": target, "relative_lift": relative_lift, "alpha": alpha, "power": power,
            "cohens_h": float(es), "n_control": int(np.ceil(n1)), "n_treatment": int(np.ceil(n1 * ratio)),
            "label": "HYPOTHETICAL experiment design - the historical dataset contains no randomized experiments."}
