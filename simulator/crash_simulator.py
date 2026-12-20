import time
import uuid

import requests
import os

BASE_URL = os.getenv("GOLDENLINK_URL", "http://127.0.0.1:8000").rstrip("/")

crash_id = f"SIM-{uuid.uuid4().hex[:8].upper()}"
response = requests.post(
    BASE_URL + "/crash",
    json={"crash_id": crash_id},
    timeout=5,
)
response.raise_for_status()
print(f"Crash {crash_id} triggered. Waiting for the 12-second verification...")
time.sleep(13)
print("Verification window complete. Check the command center and hospital dashboard.")
