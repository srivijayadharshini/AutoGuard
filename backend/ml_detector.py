
import numpy as np
from sklearn.ensemble import IsolationForest


# --------------------------------------------------
# 1. SYNTHETIC NORMAL BASELINE DATA
# --------------------------------------------------

def generate_baseline_data(samples=1500, seed=42):
    """
    Generate synthetic normal operating telemetry
    for prototype model training.
    """

    rng = np.random.default_rng(seed)

    temperature = rng.normal(55, 12, samples)
    vibration = rng.normal(2.0, 0.8, samples)
    rpm = rng.normal(2200, 700, samples)
    voltage = rng.normal(13.2, 0.5, samples)

    temperature = np.clip(temperature, 30, 80)
    vibration = np.clip(vibration, 0.5, 5)
    rpm = np.clip(rpm, 700, 4000)
    voltage = np.clip(voltage, 11.5, 14.5)

    data = np.column_stack([
        temperature,
        vibration,
        rpm,
        voltage,
    ])

    return data


# --------------------------------------------------
# 2. TRAIN ISOLATION FOREST
# --------------------------------------------------

baseline_data = generate_baseline_data()

model = IsolationForest(
    n_estimators=200,
    contamination=0.05,
    random_state=42,
)

model.fit(baseline_data)


# --------------------------------------------------
# 3. ANOMALY DETECTION
# --------------------------------------------------

def detect_anomaly(vehicle):

    features = np.array([[
        vehicle["temp"],
        vehicle["vibration"],
        vehicle["rpm"],
        vehicle["voltage"],
    ]])

    prediction = model.predict(features)[0]

    anomaly_score = model.decision_function(features)[0]

    if prediction == -1:
        result = "Anomaly"
    else:
        result = "Normal"

    return {
        "ml_status": result,
        "anomaly_score": round(float(anomaly_score), 4),
        "model": "Isolation Forest",
    }
