# GoldenLink

GoldenLink is a local demonstration of post-crash verification, mock resource
routing, pre-arrival telemetry, and bystander guidance. It is not connected to
emergency services and must not be used to coordinate real emergencies.

## Mobile SOS and on-device inference

After starting the server, open the [mobile screen](http://127.0.0.1:8000/mobile) and select **Run model**. The bundled TensorFlow Lite classifier was trained on synthetic data only. Review the [classifier guide](CLASSIFIER.md) for replays, model inputs and tests. See [mobile setup](MOBILE.md) for Wi-Fi and HTTPS instructions. Use a trusted network and fictional data only.

## Run on Windows

From the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python -m uvicorn app:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) for the command center and
[http://127.0.0.1:8000/hospital](http://127.0.0.1:8000/hospital) for the
trauma-bay dashboard. Leaflet map tiles require an internet connection.

The server, mock network, bidirectional road graph, 12-second verifier,
WebSocket events, and both dashboard pages are contained in `app.py`. The
simulator clients can be run from the project root after installing
requirements:

```powershell
python simulator\crash_simulator.py
python simulator\edge_sensor.py
```

`POST /crash` starts verification, `POST /motion` cancels a pending alert,
`POST /reset` restores demo resources, and `GET /state` returns current
availability. Crash telemetry is validated before dispatch; duplicate crash
IDs are rejected until the demo is reset.

## Side-by-side demo on port 8001

If the original server is still on 8000, launch the updated root app in a separate terminal with the virtual environment created above. Skip the launch if 8001 is already running.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001/ and click Open trauma bay. Choose cardio and simulate a crash. Without movement, after 12 seconds the nearest free ambulance and a bed at H3 should be reserved. Try a second crash and click Victim moved before time expires. The first patient should remain visible. Reset clears every incident and restores resources across all tabs.

For the simulator scripts set `$env:GOLDENLINK_URL = "http://127.0.0.1:8001"` in their PowerShell terminal. The default is port 8000.

Use the root app.py. The HTML files under frontend, and older backend helper modules are separate from the running app. Use one server worker. State lives in memory. Only use fictional data. Motion is a simulated input, never evidence that an injured person is safe. Routes are illustrative and voice playback requires a supported browser.

