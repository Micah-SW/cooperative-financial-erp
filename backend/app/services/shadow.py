"""Local, evaluation-only neural benchmark for aggregate monthly cash movement."""

from decimal import Decimal
from math import tanh
from random import Random


def evaluate(history):
    # Require observations in every month. Fitting on inferred zero gaps is unsafe.
    if len(history) < 48 or any(v is None for v in history):
        return None
    train = history[:-12]
    scale = max(map(abs, train))
    if scale == 0:
        return None
    # Only dimensionless model features and weights use floating point.
    samples = [float(v / scale) for v in history]
    rng = Random(4172)
    weights = [[rng.uniform(-0.25, 0.25) for _ in range(5)] for _ in range(3)]
    output = [rng.uniform(-0.25, 0.25) for _ in range(3)]

    def forward(i):
        features = [1, samples[i - 1], samples[i - 2], samples[i - 3], samples[i - 12]]
        hidden = [tanh(sum(a * b for a, b in zip(features, w))) for w in weights]
        return features, hidden, sum(a * b for a, b in zip(hidden, output))

    for _ in range(45):
        for i in range(12, len(train)):
            features, hidden, prediction = forward(i)
            step = 0.012 * (samples[i] - prediction)
            for j, h in enumerate(hidden):
                gradient = step * output[j] * (1 - h * h)
                for k, x in enumerate(features):
                    weights[j][k] += gradient * x
                output[j] += step * h
    error = (
        sum(
            abs(history[i] - Decimal(str(forward(i)[2])) * scale)
            for i in range(len(train), len(history))
        )
        / 12
    )
    return str(error.quantize(Decimal(".01")))
