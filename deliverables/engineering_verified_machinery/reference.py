"""Standard-library-only reference exercise on fully synthetic machine-like values."""
import csv
import math
import random
from pathlib import Path

ROOT = Path(__file__).parent
FEATURES = ('vibration_mm_s', 'temperature_c', 'load_pct')


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def sigmoid(value):
    if value >= 0:
        z = math.exp(-min(value, 700))
        return 1 / (1 + z)
    z = math.exp(max(value, -700))
    return z / (1 + z)


measurements = read_csv(ROOT / 'measurements.csv')
components = read_csv(ROOT / 'components.csv')
assert measurements and components, 'Both CSV files must contain rows'
assert len({row['sample_id'] for row in measurements}) == len(measurements), 'Duplicate measurement sample_id'
assert len({row['sample_id'] for row in components}) == len(components), 'Duplicate component sample_id'
component_by_id = {row['sample_id']: row for row in components}
joined = [(row, component_by_id[row['sample_id']]) for row in measurements if row['sample_id'] in component_by_id]
assert len(joined) == len(measurements) == len(components), 'The one-to-one join must preserve every row'

rows = []
for measurement, component in joined:
    rows.append(([float(measurement[name]) for name in FEATURES], int(measurement['needs_inspection']), component))

# Keep a stable stratified holdout using only Python's standard library.
by_class = {0: [], 1: []}
for index, (_, label, _) in enumerate(rows):
    by_class[label].append(index)
rng = random.Random(42)
train_indices, test_indices = [], []
for indices in by_class.values():
    rng.shuffle(indices)
    test_count = max(1, round(len(indices) * .25))
    test_indices.extend(indices[:test_count])
    train_indices.extend(indices[test_count:])

means = [sum(rows[index][0][column] for index in train_indices) / len(train_indices) for column in range(len(FEATURES))]
scales = []
for column, mean in enumerate(means):
    variance = sum((rows[index][0][column] - mean) ** 2 for index in train_indices) / len(train_indices)
    scales.append(math.sqrt(variance) or 1.0)

def vector(index):
    values = rows[index][0]
    return [(value - mean) / scale for value, mean, scale in zip(values, means, scales)]

# Small batch-gradient logistic regression; this code is educational, not diagnostic software.
weights = [0.0] * len(FEATURES)
bias = 0.0
rate = .15
for _ in range(1200):
    grad_w = [0.0] * len(FEATURES)
    grad_b = 0.0
    for index in train_indices:
        x = vector(index)
        error = sigmoid(sum(w * value for w, value in zip(weights, x)) + bias) - rows[index][1]
        grad_b += error
        for column, value in enumerate(x):
            grad_w[column] += error * value
    bias -= rate * grad_b / len(train_indices)
    weights = [w - rate * gradient / len(train_indices) for w, gradient in zip(weights, grad_w)]

def metrics(indices, prediction):
    tp = sum(rows[index][1] == 1 and prediction(index) == 1 for index in indices)
    fp = sum(rows[index][1] == 0 and prediction(index) == 1 for index in indices)
    fn = sum(rows[index][1] == 1 and prediction(index) == 0 for index in indices)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1

majority_label = int(sum(rows[index][1] for index in train_indices) > len(train_indices) / 2)
baseline = metrics(test_indices, lambda _index: majority_label)
logistic = metrics(test_indices, lambda index: int(sigmoid(sum(w * value for w, value in zip(weights, vector(index))) + bias) >= .5))
print(f'majority: precision={baseline[0]:.3f} recall={baseline[1]:.3f} f1={baseline[2]:.3f}')
print(f'logistic: precision={logistic[0]:.3f} recall={logistic[1]:.3f} f1={logistic[2]:.3f}')
print(f'joined_rows={len(joined)} unmatched_measurements={len(measurements)-len(joined)} unmatched_components={len(components)-len(joined)} positives={sum(row[1] for row in rows)}')
print('warning=synthetic teaching data only; not a machine condition assessment')
