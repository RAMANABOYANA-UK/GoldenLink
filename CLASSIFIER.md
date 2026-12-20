# GoldenLINK mobile classifier prototype

Extract the ZIP before running. On Windows with Python 3.14 and the Python launcher, double-click Start-Mobile.cmd. Use a trusted Wi-Fi network. The computer and phones must use the same address and port. Open /mobile on the phone and /hospital on the computer. No login is required. Anyone who can reach this server can change the simulation. Do not enter personal data.

## Walkthrough

1. In Impact classifier, select Collision and press Run model. Review the speed trace, the duration and jerk, and all five outputs. Replay is local only.
2. Select Phone drop, Pothole, Speed breaker and Door slam. Expand Edit model inputs and drag the sliders. Run model resets the sliders to the selected preset. These presets match the centers of synthetic training distributions. They are demonstrations, not field tests.
3. Select a demo specialist and tap Test impact to run the collision fixture and start the countdown. Cancel to stand down, or let the timer finish to send a simulated SOS. Manual SOS bypasses the model. The 112 dialer is real, never use it for testing.
4. In the trauma bay, accept or decline. Declining releases the reservation and tries a different compatible facility. Reset from the command center. No real hospital or emergency service receives anything.
5. See MOBILE.md for trusted HTTPS and offline testing. On unencrypted Wi-Fi, manual SOS and replays work while connected. Sensors, GPS and offline installation require a secure context and permissions. Keep the app visible. Never test by crashing or throwing a phone.

## What actually runs

The browser loads local TensorFlow.js CPU and TFLite WebAssembly assets. No inference API, CDN or server-side Python model is used. The model is assets/crash.tflite, float32 shape [1,8] to [1,5]. A fully connected layer with 20 ReLU units feeds five logits and softmax. Output order is collision, phone drop, pothole, speed breaker, door slam. The 2,016-byte model needs the larger bundled runtime.

A 1.2 g linear acceleration sample triggers a 2.4 s collection period. The motion window spans 150 ms before to 550 ms after the trigger. The inputs are peak acceleration in g divided by 8, total milliseconds above 0.8 g divided by 300, log10(1 + peak angular jerk in degrees/s³) divided by 7, initial GPS speed divided by 30, two speed losses divided by 25 and two availability flags for rotation and speed. Speed samples are in m/s nearest to −1, +1 and +2 seconds with 750 ms tolerance. Angular jerk is estimated using a second difference of angular velocity over measured time intervals. Missing channels are zeroed with flags cleared. No GPS coordinates or raw motion traces go to the server. Mobile routing uses fixed simulated coordinates.

A collision label, top score below 0.75, both extra channels missing, or insufficient samples after a trigger starts precautionary demo verification. Automatic triggers can miss events. Score percentages are uncalibrated and can be extremely confident even for wrong answers. No validated operating threshold exists. Do not rely on this for medical decisions, safety or emergency response.

## Reproduction

The generator in ml/train.py defines artificial feature distributions, not crash recordings. Seed 42. It trains with Adam on 5,000 generated samples and checks 1,000 different synthetic draws from the same distributions. The observed 977/1000 agreement is only a software sanity check. Real validation needs independently labeled device traces and testing across vehicles, phone mounts, devices, sampling rates and missing signals.

From the extracted root with Python 3.14, Node 24, Edge and a virtual environment:

    python -m pip install -r backend/requirements.txt
    python -m pip install -r ml/requirements.txt --target ml/vendor
    python ml/train.py
    npm ci --prefix ml --ignore-scripts --legacy-peer-deps
    python test_mobile.py
    node test_queue.cjs
    python ml/check.py

The browser test runs its own temporary server, tests all five presets and the slider path, injects synthetic sensor events, runs an offline reload, retries a queued SOS and writes classifier-preview.png. The phone and server simulation is not a replacement for a native background emergency system. No iOS or Android hardware validation was performed.

