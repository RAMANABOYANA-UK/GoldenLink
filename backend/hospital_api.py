# backend/hospital_api.py
import random
from mock_data import HOSPITALS

def refresh_beds():
    for hid, h in HOSPITALS.items():
        # Simulate beds being freed or occupied
        delta = random.choice([-1, 0, 0, 1])
        h["beds"] = max(0, min(10, h["beds"] + delta))
    return {hid: h["beds"] for hid, h in HOSPITALS.items()}