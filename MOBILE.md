# GoldenLINK mobile training prototype

Use fictional cases only. No ambulance, SMS, emergency dispatcher or real facility is contacted. The 112 link opens a real dialer in India. Do not call for testing.

## Same Wi-Fi
On Windows with Python 3.14 and the py launcher, extract the ZIP and run Start-Mobile.cmd. Choose a trusted network and enter the Wi-Fi IPv4 address. Open the printed /mobile URL on the phone and /hospital on the computer using the same IP and port. Stop the launcher with Ctrl+C. Anyone who reaches this server can change or reset data. Avoid public exposure.

Try neuro and tap Send demo. Decline at the trauma bay to change from H1 to H3, then accept. The phone polls every three seconds. Reset from the command center between scenarios. Set H1 neuro off duty and H3 beds to zero before a new neuro case to see the unassigned outcome. Bed counts represent free beds after reservations. Changes affect new routing. Decline an existing unaccepted case to reroute it.

## Offline and device features
Plain LAN HTTP supports manual SOS and Test impact. Leave the tab open, disconnect Wi-Fi, tap SOS and reconnect within ten minutes. Check that Queued changes to a hospital response. Use the same server throughout. The server stores cases in RAM. A restart clears all state. One worker only.

For a private test with motion, GPS and offline reopening, serve the app from a trusted HTTPS origin with WebSocket support. Use your own trusted certificate matching the phone-facing hostname. For example run the following on the host with the virtual environment activated, replacing the address and certificate paths.

    python -m uvicorn app:app --host 192.168.1.42 --port 8443 --ssl-certfile cert.pem --ssl-keyfile key.pem

Open https://your-hostname:8443/mobile in Safari or Chrome. Wait for the cached message, then add to Home Screen where supported. Open from the Home Screen once while online. Test offline reopening before presenting. Grant motion permission if available. Browser support and storage retention vary. Sensor detection needs the page open. Use Test impact instead of physically jolting the phone. The 3 g setting is arbitrary and unvalidated. The browser may suspend timers. GPS is for local display only and the network uses a simulated Bengaluru location.

There is one pending phone alert per browser profile. Keep one mobile tab open. Queued alerts expire after ten minutes and need the page open or reopened for retry. An unknown response may mean the server already received the alert. Clearing on the phone does not cancel a server assignment. No communication channel means no remote delivery.

## Tests
Run python test_mobile.py and node test_queue.cjs with Node 24 and Python dependencies installed. Hardware sensors, OS background behavior and real hospitals are outside these simulated tests.
