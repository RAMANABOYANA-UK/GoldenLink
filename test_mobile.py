"""Exercise the prototype without changing any running demo server."""
import asyncio
import subprocess
import re
import app as g


async def run():
    for page in [g.HTML_PAGE, g.HOSPITAL_PAGE, g.MOBILE]:
        for script in re.findall(r'<script>(.*?)</script>', page, re.S):
            subprocess.run(['node','--check'],input=script.encode(),check=True)
    subprocess.run(['node','--check'],input=g.WORKER.encode(),check=True)
    sos = g.MobileSOS(crash_id="SOS-"+"a"*32, source="Manual SOS", required_specialist="neuro")
    first = await g.sos(sos)
    assert first["hospital"]=="H1" and g.HOSPITALS["H1"]["beds"]==3
    assert await g.sos(sos)==first and g.HOSPITALS["H1"]["beds"]==3
    second = await g.reply(g.Reply(crash_id=sos.crash_id,hospital="H1",accept=False))
    assert second["hospital"]=="H3" and g.HOSPITALS["H1"]["beds"]==4
    assert (await g.reply(g.Reply(crash_id=sos.crash_id,hospital="H3",accept=True)))["accepted"]
    await g.reset_state()
    await g.availability(g.Availability(hospital="H1",previous=g.HOSPITALS["H1"],beds=4,on_duty=["general"]))
    await g.availability(g.Availability(hospital="H3",previous=g.HOSPITALS["H3"],beds=0,on_duty=["neuro"]))
    assert (await g.sos(sos))["event"]=="NO_RESOURCE"
    assert g.AMBULANCES["A4"]["available"]
    await g.reset_state()
    await g.availability(g.Availability(hospital="H1",previous=g.HOSPITALS["H1"],beds=4,on_duty=[]))
    assert (await g.sos(sos))["hospital"]=="H3"
    await g.reset_state()
    g.verification_timeout_seconds=.01
    await g.trigger_crash(g.CrashPayload(crash_id="regular"))
    await asyncio.sleep(.1)
    assert g.outcomes["regular"]["hospital"]=="H1"
    print("Routing, idempotency, staffing, capacity, acknowledgement and scripts passed")

asyncio.run(run())

