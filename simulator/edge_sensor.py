# simulator/edge_sensor.py
import random

import requests
import os

BASE_URL = os.getenv("GOLDENLINK_URL", "http://127.0.0.1:8000").rstrip("/")

def simulate():
    crash_id = f"SIM{random.randint(100,999)}"
    payload = {
        "crash_id": crash_id,
        "impact_g": round(random.uniform(3.5, 7.0), 2),
        "victim_hr": random.randint(95, 140),
        "spo2": random.randint(85, 94),
        "required_specialist": random.choice(["neuro", "ortho", "general"]),
        "victim_age": random.randint(18, 65),
        "vehicle_type": random.choice(["two-wheeler", "car", "pedestrian"]),
        "lat": 12.9710,
        "lon": 77.6010
    }
    print(f"Sending crash {crash_id}: {payload}")
    response = requests.post(BASE_URL + "/crash", json=payload, timeout=5)
    response.raise_for_status()
    print(f"Server response: {response.json()}")

if __name__ == "__main__":
    simulate()
