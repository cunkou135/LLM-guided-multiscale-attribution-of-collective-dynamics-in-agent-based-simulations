"""Freeze observation noise on discovery scales and reuse draws across sweeps."""
from collections import defaultdict

import numpy as np
import pandas as pd

from causal_discovery._common import add_observation_noise


def noise_scale(config, experiment):
    noise = config.get("noise", {})
    override = noise.get(f"exp{experiment}_scale")
    return float(noise.get("overall_scale", 1.0) if override is None else override)


def training_scales(series, discovery):
    values = defaultdict(list)
    for run in discovery:
        for name, points in series.get(run, {}).items():
            frame = points if isinstance(points, pd.DataFrame) else points.to_frame()
            for feature, column in frame.items():
                values[name, str(feature)].append(column.astype(float).to_numpy())
    result = defaultdict(dict)
    for (name, feature), chunks in values.items():
        data = np.concatenate(chunks)
        data = data[np.isfinite(data)]
        result[name][feature] = float(data.std()) if len(data) else 0.0
    return dict(result)


def perturb_frame(frame, noise, multiplier, seed, node):
    return add_observation_noise(frame, noise.get(node, {}), multiplier, seed, node)


def perturb_series(series, fitted_scales, seeds, multiplier):
    result = {}
    for rid, signals in series.items():
        result[rid] = {}
        for node, point in signals.items():
            frame = point if isinstance(point, pd.DataFrame) else point.to_frame()
            noisy = perturb_frame(frame, fitted_scales, multiplier, seeds[rid], node)
            result[rid][node] = noisy if isinstance(point, pd.DataFrame) else noisy.iloc[:, 0]
    return result
