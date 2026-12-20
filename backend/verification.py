# backend/verification.py
import asyncio

class CrashVerifier:
    def __init__(self, timeout=12):
        self.timeout = timeout
        self.pending = {}

    async def start_verification(self, crash_id, payload, send_alert_callback):
        self.pending[crash_id] = {
            "status": "pending",
            "motion": False,
            "payload": payload
        }
        await asyncio.sleep(self.timeout)
        state = self.pending.get(crash_id)
        if not state: return
        if state["motion"] is False:
            await send_alert_callback(crash_id, "CONFIRMED", state["payload"])
        else:
            await send_alert_callback(crash_id, "CANCELLED", state["payload"])
        self.pending.pop(crash_id, None)

    def report_motion(self, crash_id):
        if crash_id in self.pending:
            self.pending[crash_id]["motion"] = True