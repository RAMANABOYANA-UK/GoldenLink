import asyncio
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response
import heapq
import json
import logging
import math
import uuid
import time
from copy import deepcopy
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("goldenlink")

app = FastAPI(title="GoldenLink", version="1.0.0")

HOSPITALS = {
    "H1": {
        "name": "Victoria Trauma Center",
        "lat": 12.9634,
        "lon": 77.5870,
        "beds": 4,
        "specialists": ["neuro", "ortho", "general"],
        "trauma_level": 1,
    },
    "H2": {
        "name": "Manipal Emergency Hospital",
        "lat": 12.9592,
        "lon": 77.6450,
        "beds": 0,
        "specialists": ["general"],
        "trauma_level": 2,
    },
    "H3": {
        "name": "St. John's Trauma Unit",
        "lat": 12.9285,
        "lon": 77.6233,
        "beds": 7,
        "specialists": ["neuro", "cardio", "general"],
        "trauma_level": 1,
    },
    "H4": {
        "name": "Rural Highway PHC",
        "lat": 13.0350,
        "lon": 77.5200,
        "beds": 1,
        "specialists": ["general"],
        "trauma_level": 3,
    },
}
AMBULANCES = {
    "A1": {"lat": 12.9716, "lon": 77.5946, "available": True, "type": "ALS"},
    "A2": {"lat": 12.9352, "lon": 77.6245, "available": True, "type": "BLS"},
    "A3": {"lat": 13.0100, "lon": 77.5500, "available": False, "type": "ALS"},
    "A4": {"lat": 12.9500, "lon": 77.6000, "available": True, "type": "ALS"},
}
for facility in HOSPITALS.values():
    facility["on_duty"] = facility["specialists"].copy()

INITIAL_HOSPITALS = deepcopy(HOSPITALS)
INITIAL_AMBULANCES = deepcopy(AMBULANCES)

NODE_COORDS = {
    "crash_site": (12.9710, 77.6010),
    "junction_1": (12.9660, 77.5950),
    "junction_2": (12.9480, 77.6150),
    "H1": (12.9634, 77.5870),
    "H2": (12.9592, 77.6450),
    "H3": (12.9285, 77.6233),
    "H4": (13.0350, 77.5200),
    "A1_pos": (12.9716, 77.5946),
    "A2_pos": (12.9352, 77.6245),
    "A4_pos": (12.9500, 77.6000),
}
ROAD_GRAPH_BASE = {
    "crash_site": {"junction_1": 2.0},
    "junction_1": {
        "junction_2": 3.5,
        "H1": 4.0,
        "H4": 8.0,
        "A1_pos": 3.0,
        "A4_pos": 2.5,
    },
    "junction_2": {"H2": 2.0, "H3": 3.0, "A2_pos": 1.5},
    "H1": {},
    "H2": {},
    "H3": {},
    "H4": {},
    "A1_pos": {},
    "A2_pos": {},
    "A4_pos": {},
}


def make_bidirectional(graph):
    bidirectional = {node: dict(edges) for node, edges in graph.items()}
    for source, edges in graph.items():
        for destination, weight in edges.items():
            bidirectional.setdefault(destination, {})
            prior_weight = bidirectional[destination].get(source, weight)
            bidirectional[destination][source] = min(prior_weight, weight)
    return bidirectional


ROAD_GRAPH = make_bidirectional(ROAD_GRAPH_BASE)


def routing_graph_for_location(crash_location):
    graph = {node: dict(edges) for node, edges in ROAD_GRAPH.items()}
    if crash_location is None or (
        crash_location["lat"] == NODE_COORDS["crash_site"][0]
        and crash_location["lon"] == NODE_COORDS["crash_site"][1]
    ):
        return graph

    latitude = math.radians(crash_location["lat"])
    graph["crash_site"] = {}
    for node in ("junction_1", "junction_2"):
        node_lat, node_lon = NODE_COORDS[node]
        node_lat = math.radians(node_lat)
        node_lon = math.radians(node_lon)
        lon_delta = math.radians(crash_location["lon"]) - node_lon
        lat_delta = latitude - node_lat
        haversine = (
            math.sin(lat_delta / 2) ** 2
            + math.cos(latitude) * math.cos(node_lat) * math.sin(lon_delta / 2) ** 2
        )
        distance = 6371 * 2 * math.asin(math.sqrt(haversine))
        graph["crash_site"][node] = distance
        graph[node]["crash_site"] = distance
    return graph


def dijkstra(graph, start, end):
    distances = {start: 0.0}
    previous = {}
    queue = [(0.0, start)]

    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances.get(node):
            continue
        if node == end:
            path = [end]
            while path[-1] != start:
                path.append(previous[path[-1]])
            path.reverse()
            return distance, path

        for neighbor, weight in graph.get(node, {}).items():
            next_distance = distance + weight
            if next_distance < distances.get(neighbor, float("inf")):
                distances[neighbor] = next_distance
                previous[neighbor] = node
                heapq.heappush(queue, (next_distance, neighbor))

    return float("inf"), []


def path_to_coords(path, crash_location=None):
    positions = dict(NODE_COORDS)
    if crash_location:
        positions["crash_site"] = (crash_location["lat"], crash_location["lon"])
    return [list(positions[node]) for node in path]


def select_ambulance(crash_location=None):
    graph = routing_graph_for_location(crash_location)
    candidates = []
    for ambulance_id, ambulance in AMBULANCES.items():
        if not ambulance["available"]:
            continue
        node = f"{ambulance_id}_pos"
        distance, path = dijkstra(graph, "crash_site", node)
        if path:
            candidates.append((distance, ambulance_id, ambulance, path))
    if not candidates:
        return None
    distance, ambulance_id, ambulance, path = min(candidates, key=lambda item: item[0])
    return ambulance_id, ambulance, distance, list(reversed(path))


def select_hospital(required_specialist, crash_location=None, excluded=()):
    graph = routing_graph_for_location(crash_location)
    candidates = []
    for hospital_id, hospital in HOSPITALS.items():
        if hospital_id in excluded or hospital["beds"] <= 0 or required_specialist not in hospital["on_duty"]:
            continue
        distance, path = dijkstra(graph, "crash_site", hospital_id)
        if not path:
            continue
        score = (
            distance
            + (hospital["trauma_level"] - 1) * 1.5
            - min(hospital["beds"], 10) * 0.2
        )
        candidates.append((score, hospital_id, hospital, distance, path))
    return min(candidates, key=lambda item: item[0]) if candidates else None


class CrashPayload(BaseModel):
    crash_id: str | None = Field(default=None, min_length=1, max_length=80)
    impact_g: float = Field(default=4.5, ge=0, le=100)
    victim_hr: int = Field(default=120, ge=0, le=300)
    spo2: int = Field(default=89, ge=0, le=100)
    required_specialist: Literal["neuro", "ortho", "cardio", "general"] = "neuro"
    victim_age: int = Field(default=32, ge=0, le=120)
    vehicle_type: str = Field(default="two-wheeler", min_length=1, max_length=40)
    lat: float = Field(default=12.9710, ge=-90, le=90)
    lon: float = Field(default=77.6010, ge=-180, le=180)


class MotionPayload(BaseModel):
    crash_id: str = Field(min_length=1, max_length=80)


class WebSocketHub:
    def __init__(self):
        self.clients = set()

    async def connect(self, websocket):
        await websocket.accept()
        self.clients.add(websocket)

    def disconnect(self, websocket):
        self.clients.discard(websocket)

    async def broadcast(self, message):
        disconnected = []
        encoded = json.dumps(message)
        for websocket in tuple(self.clients):
            try:
                await websocket.send_text(encoded)
            except (WebSocketDisconnect, RuntimeError, OSError):
                disconnected.append(websocket)
        for websocket in disconnected:
            self.disconnect(websocket)


hub = WebSocketHub()
pending = {}
verification_tasks = {}
outcomes = {}


async def publish(event):
    if event['event'] != 'VERIFYING':
        outcomes[event['crash_id']] = event
    await hub.broadcast(event)
    await hub.broadcast({'event': 'STATE', **get_network_state()})


verification_timeout_seconds = 12


async def verify_crash(crash_id):
    await asyncio.sleep(max(0, pending[crash_id]["deadline"] - time.monotonic()))
    state = pending.pop(crash_id)
    verification_tasks.pop(crash_id)
    await dispatch(crash_id, state["payload"])


async def dispatch(crash_id, packet, excluded=()):
    crash_location = {
        "lat": packet["lat"],
        "lon": packet["lon"],
    }
    ambulance = select_ambulance(crash_location)
    hospital = select_hospital(packet["required_specialist"], crash_location, excluded)
    if ambulance is None or hospital is None:
        await publish({"event": "NO_RESOURCE", "crash_id": crash_id,
                       "reason": "No free ambulance" if not ambulance else "No reachable bed with the requested specialist"})
        return

    ambulance_id, _, ambulance_distance, ambulance_path = ambulance
    _, hospital_id, hospital_data, hospital_distance, hospital_path = hospital
    AMBULANCES[ambulance_id]["available"] = False
    HOSPITALS[hospital_id]["beds"] -= 1
    await publish(
        {
            "event": "DISPATCH",
            "accepted": False,
            "excluded": list(excluded),
            "crash_id": crash_id,
            "ambulance": ambulance_id,
            "ambulance_type": AMBULANCES[ambulance_id]["type"],
            "hospital": hospital_id,
            "hospital_km": round(hospital_distance, 2),
            "trauma_level": hospital_data["trauma_level"],
            "hospital_name": hospital_data["name"],
            "amb_path_coords": path_to_coords(ambulance_path, crash_location),
            "hosp_path_coords": path_to_coords(hospital_path, crash_location),
            "eta_ambulance_km": round(ambulance_distance, 2),
            "trauma_packet": packet,
            "hospital_beds_remaining": HOSPITALS[hospital_id]["beds"],
            "hospital_specialists": hospital_data["specialists"],
        }
    )



def get_network_state():
    return {
        "ambulances": deepcopy(AMBULANCES),
        "hospitals": deepcopy(HOSPITALS),
        "pending_crashes": list(pending),
        "verification": [{"id": key, "remaining": max(0, item["deadline"] - time.monotonic()),
                          "point": [item["payload"]["lat"], item["payload"]["lon"]]}
                         for key, item in pending.items()],
        "outcomes": list(outcomes.values()),
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await hub.connect(websocket)
    try:
        await websocket.send_text(json.dumps({"event": "STATE", **get_network_state()}))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(websocket)


@app.get("/", response_class=HTMLResponse)
async def command_center():
    return HTML_PAGE


@app.get("/hospital", response_class=HTMLResponse)
async def hospital_dashboard():
    return HOSPITAL_PAGE


@app.get("/state")
async def state():
    return get_network_state()


@app.post("/crash")
async def trigger_crash(data: CrashPayload):
    crash_id = data.crash_id or f"C{uuid.uuid4().hex[:8].upper()}"
    if crash_id in pending or crash_id in outcomes:
        raise HTTPException(status_code=409, detail="Crash ID has already been used")

    payload = data.model_dump(exclude={"crash_id"})
    pending[crash_id] = {"deadline": time.monotonic() + verification_timeout_seconds, "payload": payload}
    verification_tasks[crash_id] = asyncio.create_task(verify_crash(crash_id))
    await publish(
        {
            "event": "VERIFYING",
            "crash_id": crash_id,
            "seconds": verification_timeout_seconds,
        }
    )
    return {"status": "verification_started", "crash_id": crash_id}


@app.post("/motion")
async def report_motion(data: MotionPayload):
    state = pending.get(data.crash_id)
    if state is None:
        raise HTTPException(status_code=404, detail="No crash is awaiting verification")
    if time.monotonic() >= state["deadline"]:
        raise HTTPException(status_code=409, detail="Verification window closed")
    pending.pop(data.crash_id)
    verification_tasks.pop(data.crash_id).cancel()
    await publish({"event": "CANCELLED", "crash_id": data.crash_id})
    return {"status": "motion_recorded", "crash_id": data.crash_id}


@app.post("/reset")
async def reset_state():
    for task in verification_tasks.values():
        task.cancel()
    verification_tasks.clear()
    pending.clear()
    outcomes.clear()
    AMBULANCES.clear()
    AMBULANCES.update(deepcopy(INITIAL_AMBULANCES))
    HOSPITALS.clear()
    HOSPITALS.update(deepcopy(INITIAL_HOSPITALS))
    await hub.broadcast({"event": "RESET", **get_network_state()})
    return {"status": "reset"}


@app.post("/refresh_beds")
async def refresh_beds():
    beds = {hospital_id: hospital["beds"] for hospital_id, hospital in HOSPITALS.items()}
    await hub.broadcast({"event": "STATE", **get_network_state()})
    return {"beds": beds}


STYLE = """<style>
*{box-sizing:border-box}
body{margin:0;background:#0b1621;color:#eef5fc;font:16px/1.5 system-ui}
header,nav,.row{display:flex;flex-wrap:wrap;align-items:center;gap:12px}
header{padding:16px 4%;border-bottom:1px solid #344353;justify-content:space-between}
strong{color:#ffca55;font-size:21px}small,a{color:#8adfdb}
main{width:94%;max-width:1500px;margin:22px auto;display:grid;gap:18px;grid-template-columns:1.5fr 1fr}
section,article{padding:18px;border:1px solid #304457;border-radius:14px;background:#122334;margin-bottom:16px;overflow-wrap:anywhere}
article{border-left:4px solid #65dbcb;background:#182e42;margin:12px 0 0}
h2,h3,p{margin:0 0 10px}h2{font-size:19px}
button,select{padding:10px 14px;background:#28445b;color:white;border:0;border-radius:8px;font:inherit;cursor:pointer}
button.primary{background:#ffca55;color:#152030;font-weight:700}
button:disabled{opacity:.55;cursor:default}
#map{height:46vh;min-height:300px;background:#20364a;border-radius:10px}
#network,#connection,li{margin:8px 0}
#network{white-space:pre-line;font-size:14px}
#error,#connection{color:#ffce72}
#patients{grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr))}
@media(max-width:820px){main{display:flex;flex-direction:column}aside{order:-1}#map{height:320px}}
</style>"""

LIVE = r"""<script>
const el = id => document.getElementById(id);
function line(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}
function connect() {
  const socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  socket.onclose = () => {
    el('connection').textContent = 'Offline · last known state · reconnecting…';
    document.querySelectorAll('[data-live]').forEach(button => button.disabled = true);
    setTimeout(connect, 1500);
  };
  socket.onmessage = event => {
    const state = JSON.parse(event.data);
    if (!['STATE','RESET'].includes(state.event)) return;
    el('connection').textContent = '● Connected';
    document.querySelectorAll('[data-live]').forEach(button => button.disabled = false);
    render(state);
  };
}
</script>"""

HTML_PAGE = r"""<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GoldenLINK | Command center</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" media="print" onload="this.media='all'">
""" + STYLE + """</head><body>
<header><strong>GoldenLINK / Command center</strong><small>SIMULATION · No emergency call is placed</small>
<a href="/mobile">Mobile SOS</a><a href="/hospital" target="_blank" rel="noopener">Open trauma bay ↗</a><span id="connection">Connecting…</span></header>
<main><div>
<section><h2>Bengaluru · Mock road network</h2>
<div id="map">Map unavailable or loading. Dispatch controls work independently.</div>
<small>Blue · Pickup &nbsp; / &nbsp; Red · Hospital transfer &nbsp; / &nbsp; Latest dispatch shown</small></section>
<section><h2>Resource availability</h2><div id="network"></div></section>
</div><aside>
<section><h2>Crash simulator</h2>
<p>Report movement within 12 seconds to cancel. Otherwise the demo attempts dispatch.</p>
<nav><label>Specialist <select id="specialist"><option>neuro</option><option>ortho</option><option>cardio</option><option>general</option></select></label>
<button class="primary" data-live disabled id="crashButton">Simulate crash</button>
<button data-live disabled id="resetButton">Reset demo</button></nav>
<div role="alert" id="error"></div><div id="pending"></div></section>
<section><h2>Incident log</h2><div aria-live="polite" id="log"></div></section>
<section id="aid" hidden><h2>Bystander co-pilot</h2>
<ol><li>Check for danger. Call local emergency services immediately and follow the dispatcher.</li>
<li>Check responsiveness and breathing. If unresponsive and breathing abnormally or not at all, start CPR with dispatcher guidance.</li>
<li>For severe bleeding press firmly with a clean cloth, avoiding any embedded object.</li>
<li>Avoid moving the person unless essential for safety or lifesaving care. Leave the helmet on unless essential for airway care or CPR.</li>
<li>Keep the person warm and monitor breathing.</li></ol>
<button id="voice">Read aloud</button> <button id="stop">Stop</button>
<a href="https://www.gov.uk/guidance/the-highway-code/annex-7-first-aid-on-the-road">First aid reference</a></section>
</aside></main>""" + LIVE + r"""
<script>
let snapshot, map, layers, animation, countdown;
async function post(path, payload={}) {
  el('error').textContent = '';
  try {
    const response = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    if (!response.ok) throw Error((await response.json()).detail);
  } catch(error) { el('error').textContent = error.message; }
}
el('crashButton').onclick = () => post('/crash',{required_specialist:el('specialist').value});
el('resetButton').onclick = () => post('/reset');
el('stop').onclick = () => window.speechSynthesis?.cancel();
el('voice').onclick = () => {
  if (!window.speechSynthesis) return el('error').textContent = 'Speech unavailable in this browser.';
  speechSynthesis.cancel();
  speechSynthesis.speak(new SpeechSynthesisUtterance('Simulation. ' + el('aid').querySelector('ol').innerText));
};
function render(s) {
  snapshot = s;
  el('network').textContent = Object.entries(s.ambulances).map(([id,a]) =>
    id+' '+a.type+' · '+(a.available?'free':'busy')).join('   /   ')+'\n'+
    Object.values(s.hospitals).map(h=>h.name+' · '+h.beds+' beds · Level '+h.trauma_level+' · '+(h.on_duty.join(', ') || 'no doctor on duty')).join('\n');
  clearInterval(countdown);
  el('pending').replaceChildren();
  const timers = s.verification.map(v=>{
    const card = line(el('pending'),'article','');
    const label = line(card,'h3','');
    const button = line(card,'button','Victim moved · Cancel');
    button.dataset.live = '';
    button.onclick = () => post('/motion',{crash_id:v.id});
    const until = performance.now()+v.remaining*1000;
    return () => {
      const left = Math.max(0,Math.ceil((until-performance.now())/1000));
      label.textContent = v.id+' · Verifying · '+left+' s';
      if (!left) button.disabled = true;
    };
  });
  const tick = () => timers.forEach(update=>update());
  tick();
  if (timers.length) countdown = setInterval(tick,150);
  el('log').textContent = s.outcomes.length?'':'Waiting for a completed verification.';
  for (const d of [...s.outcomes].reverse()) {
    const card = line(el('log'),'article','');
    line(card,'h3',d.crash_id+' · '+({DISPATCH:'Dispatched',CANCELLED:'Cancelled by motion',NO_RESOURCE:'Unassigned'})[d.event]);
    if (d.reason) line(card,'p',d.reason);
    if (d.event==='DISPATCH') {
      line(card,'p',d.ambulance+' '+d.ambulance_type+' → Scene ('+d.eta_ambulance_km+' km) → '+d.hospital_name+' ('+d.hospital_km+' km)');
      line(card,'small','Level '+d.trauma_level+' · '+d.trauma_packet.required_specialist+' · '+d.hospital_beds_remaining+' beds after reservation');
    }
  }
  el('aid').hidden = !timers.length && !s.outcomes.some(d=>d.event!=='CANCELLED');
  if (el('aid').hidden) window.speechSynthesis?.cancel();
  if (map) draw(s);
}
function draw(s) {
  layers.clearLayers();
  cancelAnimationFrame(animation);
  const bounds = [];
  function pin(point,label,color) {
    bounds.push(point);
    const text = document.createElement('span');
    text.textContent = label;
    return L.circleMarker(point,{radius:8,color:'white',weight:2,fillColor:color,fillOpacity:1})
      .addTo(layers).bindTooltip(text);
  }
  for(const h of Object.values(s.hospitals)) pin([h.lat,h.lon],h.name+' · '+h.beds+' beds',h.beds?'#008574':'#596573');
  for(const [id,a] of Object.entries(s.ambulances)) if(a.available) pin([a.lat,a.lon],id+' '+a.type,'#145be2');
  for(const v of s.verification) pin(v.point,v.id,'#ef9300');
  const d = s.outcomes.findLast(item=>item.event==='DISPATCH');
  if(d) {
    const pickup = d.amb_path_coords, transfer = d.hosp_path_coords;
    L.polyline(pickup,{color:'#145be2'}).addTo(layers);
    L.polyline(transfer,{color:'#d82b45',dashArray:'8 6'}).addTo(layers);
    pin(transfer[0],d.crash_id,'#d82b45');
    const points = pickup.concat(transfer.slice(1));
    const vehicle = pin(points[0],d.ambulance,'#145be2');
    const start = performance.now();
    function move(now) {
      const position = Math.max(0,(now-start)/1400);
      const index = Math.floor(position);
      if(index>=points.length-1) return vehicle.setLatLng(points.at(-1));
      vehicle.setLatLng(points[index].map((n,i)=>n+(points[index+1][i]-n)*(position-index)));
      animation = requestAnimationFrame(move);
    }
    move(start);
  }
  map.fitBounds(bounds,{padding:[24,24]});
}
connect();
function initMap() {
  el('map').replaceChildren();
  map = L.map('map').setView([12.96,77.6],12);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap contributors'}).addTo(map);
  layers = L.layerGroup().addTo(map);
  if(snapshot) draw(snapshot);
}
</script>
<script async src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" onload="initMap()"></script>
</body></html>"""

HOSPITAL_PAGE = """<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GoldenLINK | Trauma bay</title>""" + STYLE + """</head><body>
<header><strong>GoldenLINK / Trauma bay</strong><small>SIMULATION · All hospitals</small>
<a href="/">Command center</a><span id="connection">Connecting…</span></header>
<details style="padding:16px"><summary>Manage demo staffing & free beds</summary><main id="roster"></main></details>
<p id="feedback" role="alert"></p><main id="patients" aria-live="polite"></main>""" + LIVE + r"""
<script>
async function update(path, payload) {
  try {
    const res = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    el('feedback').textContent = res.ok ? '' : 'Update refused. Check current assignment.';
  } catch { el('feedback').textContent = 'Offline. Update failed.'; }
}
function render(s) {
  el('roster').replaceChildren();
  for(const [id,h] of Object.entries(s.hospitals)){
    const box = line(el('roster'),'section','');
    line(box,'h3',h.name+' · '+h.beds+' free beds');
    const send = (beds,on_duty)=>update('/availability',{hospital:id,beds,on_duty,previous:h});
    line(box,'button','− bed').onclick=()=>send(Math.max(0,h.beds-1),h.on_duty);
    line(box,'button','+ bed').onclick=()=>send(h.beds+1,h.on_duty);
    for(const doctor of h.specialists){
      const active = h.on_duty.includes(doctor);
      const label = line(box,'p','');
      line(label,'button',doctor+(active?' · On duty':' · Off duty')).onclick=()=>
        send(h.beds,active?h.on_duty.filter(x=>x!==doctor):[...h.on_duty,doctor]);
    }
  }
  const patients = el('patients');
  const queue = s.outcomes.filter(d=>d.event==='DISPATCH').reverse();
  patients.textContent = queue.length?'':'Waiting for confirmed dispatch…';
  for(const d of queue) {
    const p = d.trauma_packet;
    const card = line(patients,'section','');
    line(card,'small',d.crash_id+' · '+d.ambulance+' / '+d.ambulance_type);
    line(card,'h2',d.hospital_name);
    line(card,'strong','Required specialist · '+p.required_specialist);
    line(card,'p','Level '+d.trauma_level+' · '+s.hospitals[d.hospital].beds+' beds remaining');
    line(card,'p','Pickup '+d.eta_ambulance_km+' km · Transfer '+d.hospital_km+' km');
    if (d.accepted) line(card,'strong','Accepted by demo hospital');
    else {
      const reply = accept => update('/reply',{crash_id:d.crash_id,hospital:d.hospital,accept});
      line(card,'button','Accept case').onclick = ()=>reply(true);
      line(card,'button','Decline & reroute').onclick = ()=>reply(false);
    }
    const packet = line(card,'article','');
    line(packet,'h3','Pre-arrival telemetry');
    if (p.source) {
      line(packet,'p',p.source+' · Demo coordinates · No patient vitals supplied');
      continue;
    }
    line(packet,'p','Age '+p.victim_age+' · '+p.vehicle_type);
    line(packet,'strong',p.victim_hr+' bpm · SpO₂ '+p.spo2+'%');
    line(packet,'p','Impact '+p.impact_g+' G');
  }
}
connect();
</script></body></html>"""

class MobileSOS(BaseModel):
    crash_id: str = Field(pattern=r"^SOS-[a-f0-9]{32}$")
    source: Literal["Manual SOS", "Motion demo", "Phone motion"]
    required_specialist: Literal["general", "neuro", "ortho", "cardio"]


@app.post("/sos")
async def sos(data: MobileSOS):
    if data.crash_id in pending:
        raise HTTPException(409, "ID in use")
    if data.crash_id not in outcomes:
        packet = data.model_dump(exclude={"crash_id"})
        packet.update(lat=12.971, lon=77.601)
        await dispatch(data.crash_id, packet)
    return outcomes[data.crash_id]


class Availability(BaseModel):
    hospital: Literal["H1", "H2", "H3", "H4"]
    beds: int = Field(ge=0, le=100)
    on_duty: list[str]
    previous: dict


@app.post("/availability")
async def availability(data: Availability):
    facility = HOSPITALS[data.hospital]
    if data.previous != facility:
        raise HTTPException(409, "Availability changed")
    if not set(data.on_duty).issubset(facility["specialists"]):
        raise HTTPException(422, "Unknown specialist")
    facility.update(beds=data.beds, on_duty=data.on_duty)
    await hub.broadcast({"event": "STATE", **get_network_state()})
    return facility


class Reply(BaseModel):
    crash_id: str
    hospital: str
    accept: bool


@app.post("/reply")
async def reply(data: Reply):
    case = outcomes.get(data.crash_id, {})
    if case.get("hospital") != data.hospital or case["accepted"]:
        raise HTTPException(409, "Assignment changed")
    facility = HOSPITALS[data.hospital]
    packet = case["trauma_packet"]
    if data.accept:
        if packet["required_specialist"] not in facility["on_duty"]:
            raise HTTPException(409, "Doctor unavailable. Decline to reroute.")
        case["accepted"] = True
        await hub.broadcast({"event": "STATE", **get_network_state()})
    else:
        facility["beds"] += 1
        AMBULANCES[case["ambulance"]]["available"] = True
        await dispatch(data.crash_id, packet, [*case["excluded"], data.hospital])
    return outcomes[data.crash_id]


@app.get("/mobile", response_class=HTMLResponse)
async def mobile():
    return MOBILE


@app.get("/sos-worker.js")
async def worker():
    return Response(WORKER, media_type="application/javascript")


ASSETS = Path(__file__).resolve().parent / "assets"
app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
CACHE_FILES = ["/mobile"] + ["/assets/" + f.name for f in ASSETS.iterdir()
                              if f.suffix in {".js", ".wasm", ".tflite"}]
WORKER = "const files=" + json.dumps(CACHE_FILES) + ";\n" + r"""
const cacheName='goldenlink-sos-tflite-v3';
self.addEventListener('install',event=>event.waitUntil(
  caches.open(cacheName).then(cache=>cache.addAll(files)).then(()=>self.skipWaiting())
));
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url);
  if(url.origin===location.origin && files.includes(url.pathname) && event.request.method==='GET'){
    event.respondWith(caches.open(cacheName).then(async cache=>
      await cache.match(url.pathname) || fetch(event.request)));
  }
});
"""

MOBILE = r"""<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0b1821"><meta name="apple-mobile-web-app-capable" content="yes">
<title>GoldenLINK SOS</title><link rel="icon" href="data:,">
<style>
*{box-sizing:border-box}body{background:#0b1821;color:#f4f9fc;font:16px/1.45 system-ui;margin:0}
main{max-width:510px;margin:auto;padding:18px 18px 45px}header,nav{display:flex;align-items:center;justify-content:space-between;gap:10px}
header{font-weight:800;font-size:22px}span{color:#ffd271}small{color:#92dad3;font-size:13px}
section{margin:17px 0;background:#142736;border:1px solid #294456;border-radius:20px;padding:16px}
p{margin:8px 0}h2{font-size:18px;margin:0 0 10px}
button,select,a{font:inherit;background:#284559;color:white;border:none;border-radius:12px;padding:13px;cursor:pointer;text-align:center;display:block;text-decoration:none;flex:1}
button:disabled{opacity:.45}button[hidden]{display:none}
#sos{margin:25px auto;border-radius:50%;width:175px;height:175px;background:linear-gradient(140deg,#fa655c,#b2223b);box-shadow:0 0 0 8px #ed49542b,0 0 0 16px #ed495412;font-size:46px;font-weight:850}
#sos small{display:block;color:white;letter-spacing:1px}#call{background:#ffd271;color:#13202b;font-weight:750}
#status{font-size:18px;font-weight:650;overflow-wrap:anywhere}#stop{width:100%;background:#a63545}#cache,#sensor,#location{display:block;margin:10px 0}
</style></head><body><main>
<header>Golden<span>LINK</span> <small id="net" style="margin-left:auto">Checking server…</small></header>
<p>Training only · No real ambulance or hospital is contacted.</p>
<a id="call" href="tel:112">Real emergency in India? Dial 112</a>
<section>
<nav><label for="specialist">Demo specialist</label><select id="specialist"><option>general</option><option>neuro</option><option>ortho</option><option>cardio</option></select></nav>
<button id="sos">SOS<small>SEND DEMO</small></button>
<p role="status" id="status">Ready for a simulated emergency.</p>
<small id="storage"></small>
<button hidden id="stop">Cancel countdown</button>
<button hidden id="clear">Dismiss on this phone</button>
</section>
<section id="classifier">
<small>ON DEVICE &nbsp; / &nbsp; TFLITE · EXPERIMENTAL</small>
<h2>Impact classifier</h2>
<p id="modelState" role="status">Loading local network…</p>
<p>Trained on synthetic events only. These scores cannot establish whether anyone is safe.</p>
<nav><select id="scenario" aria-label="Synthetic event" style="min-width:0;width:54%">
<option>Collision</option><option>Phone drop</option><option>Pothole</option><option>Speed breaker</option><option>Door slam</option></select>
<button id="replay" disabled>Run model</button></nav>
<details id="custom" style="margin-top:14px">
<summary>Edit model inputs</summary>
<small>Changing any slider runs the local model without sending an SOS.</small>
<div id="inputs"></div></details>
<div id="report" hidden>
<p id="result" aria-live="polite"></p>
<svg id="curve" viewBox="0 0 300 72" style="width:100%;background:#0b1821;border-radius:12px" aria-label="Speed before impact and one and two seconds later">
<polyline id="trace" stroke="#66ded0" stroke-width="3" fill="none"/></svg>
<small id="metrics"></small><div id="scores"></div>
<p id="decision"></p></div>
<p>Replays show a prediction only. Test impact below runs the collision sample through the SOS countdown.</p>
</section>
<section><h2>Live sensor</h2>
<nav><button id="arm">Enable sensor</button><button id="test">Test impact</button></nav>
<small id="sensor">Experimental · Screen must stay open. Never rely on this to detect a crash.</small>
<p>A 1.2 g trigger collects 2.4 seconds of data. Collision or uncertain scores start a 12-second demo countdown. Optional GPS speed stays on this device.</p></section>
<section><h2>My location</h2><p>Demo dispatch uses a fixed Bengaluru point. Your GPS stays on this phone.</p>
<button id="gps">Show coordinates</button><small id="location"></small></section>
<small id="cache">Offline reopening requires an initial secure connection.</small>
<p>Keep this page open or reopen it to retry queued alerts. Alerts older than 10 minutes expire. No signal means no remote delivery.</p>
<nav><a href="/">Command center</a><a href="/hospital">Trauma bay</a></nav>
</main>
<script defer src="/assets/tf-core.min.js"></script>
<script defer src="/assets/tf-backend-cpu.min.js"></script>
<script defer src="/assets/tf-tflite.min.js"></script>
<script>
const id=name=>document.getElementById(name);
const key='goldenlink.mobile.v1';
let job=null,busy=false,armed=false,nextCheck=0,lastSample=0;
try {job=JSON.parse(localStorage.getItem(key));} catch {}
function save(value){
  job=value;
  try {
    if(job) localStorage.setItem(key,JSON.stringify(job)); else localStorage.removeItem(key);
    id('storage').textContent='';
  } catch {id('storage').textContent='Storage unavailable. Keep this page open. Closing it may lose the alert.';}
}
function message(text){id('status').textContent=text;}
function controls(){
  const waiting=job && job.phase==='waiting';
  id('stop').hidden=!waiting;
  id('clear').hidden=!job || waiting || busy;
  id('clear').textContent=job?.phase==='queued'?'Stop local retries · Delivery may be unknown':'Dismiss on this phone';
  id('sos').disabled=!!job && !waiting;
  id('test').disabled=!!job || !network;
  id('specialist').disabled=!!job;
}
function begin(source){
  if(job && job.phase!=='waiting')return;
  const token=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
  save({packet:{crash_id:'SOS-'+token,source,required_specialist:id('specialist').value},
    phase:source==='Manual SOS'?'queued':'waiting',start:Date.now()});
  nextCheck=0; tick();
}
id('sos').onclick=()=>begin('Manual SOS');

id('stop').onclick=id('clear').onclick=()=>{
  if(busy && job?.phase!=='waiting')return;
  const cancelled=job?.phase==='waiting';
  save(null);controls();message(cancelled?'Cancelled before transmission.':'Cleared locally. Server assignments are unchanged.');
};
function display(d){
  if(!d)return 'Server has no current record. No assignment confirmed.';
  if(d.event==='NO_RESOURCE')return 'Unassigned · '+d.reason;
  return (d.accepted?'Accepted by demo hospital':'Awaiting demo hospital confirmation')+' · '+d.hospital_name+' · '+d.ambulance+' '+d.ambulance_type+' · '+d.trauma_packet.required_specialist;
}
async function tick(){
  const now=Date.now();
  if(job?.phase==='waiting'){
    const left=Math.ceil((job.start+12000-now)/1000);
    if(left>0){message('Possible impact · Sending demo in '+left+' s');controls();return;}
    save({...job,phase:'queued'});nextCheck=0;
  }
  if(job?.phase==='queued' && now-job.start>600000 && !busy){
    save({...job,phase:'expired'});message('Expired. Delivery unconfirmed. No more attempts.');
  }
  if(job?.phase==='expired')message('Expired. Delivery unconfirmed. No more attempts.');
  controls();
  if(busy || now<nextCheck)return;
  const current=job, sending=current?.phase==='queued';
  busy=true;controls();
  if(sending)message('Trying demo server…');
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),4000);
  try{
    const response=await fetch(sending?'/sos':'/state',{signal:controller.signal,cache:'no-store',
      ...(sending?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(current.packet)}:{})});
    if(!response.ok)throw Error();
    const data=await response.json();
    id('net').textContent='● Demo online';
    if(job!==current)return;
    if(sending){
      if(data.crash_id!==current.packet.crash_id)throw Error();
      save({...current,phase:'received',last:display(data)});
      message(job.last);
    }else if(current?.phase==='received'){
      const last=display(data.outcomes.find(d=>d.crash_id===current.packet.crash_id));
      if(last!==current.last)save({...current,last});
      message(last);
    }
  }catch{
    id('net').textContent='Server offline';
    if(job===current && sending)message('Queued on phone · Delivery unconfirmed. Retrying automatically.');
    if(job===current && current?.phase==='received')message('Last known only · '+current.last);
  }finally{
    clearTimeout(timer);busy=false;controls();nextCheck=job!==current && !sending?0:Date.now()+3000;
  }
}
const labels=['Collision','Phone drop','Pothole','Speed breaker','Door slam'];
let network=null, samples=[], speeds=[],watch=null,trigger=null,windowTimer=null;
async function loadNetwork(){
  try{
    await tf.setBackend('cpu');
    await tf.ready();
    tflite.setWasmPath(location.origin+'/assets/');
    network=await tflite.loadTFLiteModel('/assets/crash.tflite',{numThreads:1});
    id('modelState').textContent='Ready · TFLite WASM · 8 inputs → 20 ReLU → 5 scores';
    fillInputs();
    id('replay').disabled=false;
    controls();
  }catch(error){
    console.error(error);
    id('modelState').textContent='Model unavailable. Manual demo SOS remains available.';
  }
}
// Three angular velocity measurements at actual timestamps give angular jerk.
function extract(rows,curve){
  let peak=0,duration=0,jerk=null;
  for(let i=0;i<rows.length;i++){
    const a=rows[i],b=rows[i-1],c=rows[i-2];
    peak=Math.max(peak,a.g);
    if(!b)continue;
    const dt=(a.t-b.t)/1000;
    if(dt<=0 || dt>.12)continue;
    if(b.g>=.8)duration+=dt*1000;
    if(!c || !a.r || !b.r || !c.r)continue;
    const prev=(b.t-c.t)/1000;
    if(prev<=0 || prev>.12)continue;
    const d=a.r.map((v,k)=>2*((v-b.r[k])/dt-(b.r[k]-c.r[k])/prev)/(dt+prev));
    jerk=Math.max(jerk||0,Math.hypot(...d));
  }
  return features(peak,duration,jerk,curve);
}
function features(peak,duration,jerk,curve){
  const [v0,v1,v2]=curve||[0,0,0];
  return {peak,duration,jerk,curve,values:[peak/8,duration/300,Math.log10(1+(jerk||0))/7,
    v0/30,(v0-v1)/25,(v0-v2)/25,Number(jerk!==null),Number(!!curve)]};
}
function fixture(index){
  const [peak,length,j,curve]=[
    [5,180,190000,[20,8,3]],[7,30,1700000,[1,1,1]],
    [3,60,145000,[16,15.3,15.2]],[1.6,260,32000,[7,6,6.5]],
    [2.4,30,40000,[0,0,0]]][index];
  const rows=[];
  for(let t=-100;t<=500;t+=10){
    rows.push({t,g:t>=0 && t<length?peak:0,r:[t===10?j*.00005:0,0,0]});
  }
  return extract(rows,curve);
}
function classify(f,source){
  try{
    if(!network)throw Error('Not ready');
    const scores=tf.tidy(()=>{
      const output=network.predict(tf.tensor2d([f.values]));
      return Array.from(output.dataSync());
    });
    if(scores.length!==5 || !scores.every(Number.isFinite))throw Error('Invalid output');
    const best=scores.indexOf(Math.max(...scores));
    const uncertain=scores[best]<.75 || (!f.curve && f.jerk===null);
    const alert=best===0 || uncertain;
    id('report').hidden=false;
    id('result').textContent=(source==='Phone motion'?'Sensor':'Synthetic')+' · '+labels[best]+(uncertain?' · uncertain':'');
    id('curve').style.display=f.curve?'block':'none';
    if(f.curve)id('trace').setAttribute('points',f.curve.map((v,i)=>(12+i*138)+','+(62-v*50/Math.max(20,...f.curve))).join(' '));
    id('metrics').textContent='Speed (−1, +1, +2 s): '+(f.curve?f.curve.map(v=>v.toFixed(1)).join(' → ')+' m/s':'unavailable')+
      ' · '+f.peak.toFixed(1)+' g · '+Math.round(f.duration)+' ms above 0.8 g · Angular jerk '+(f.jerk===null?'unavailable':Math.round(f.jerk)+' °/s³');
    id('scores').replaceChildren();
    scores.forEach((p,i)=>{
      const row=document.createElement('div');
      row.style.cssText='margin-top:9px;padding:5px;border-radius:5px;background:linear-gradient(90deg,#235f64 '+(100*p)+'%,#0b1821 0)';
      row.textContent=labels[i]+' · '+(100*p).toFixed(1)+'%';
      id('scores').append(row);
    });
    id('decision').textContent=alert?'Policy · Start verification':'Policy · No automatic countdown. Use manual SOS if needed.';
    if(source && alert && !job){disarm();begin(source);}
    return scores;
  }catch(error){
    console.error(error);
    id('modelState').textContent='Prediction failed. No automatic classification.';
    if(source==='Phone motion' && !job){disarm();begin(source);}
  }
}
const specs=[
  ['Peak (g)',12,.1],['Time above 0.8 g (ms)',600,10],['Angular jerk (°/s³)',2000000,1000],
  ['Speed before (m/s)',45,.1],['Speed at +1 s (m/s)',45,.1],['Speed at +2 s (m/s)',45,.1]
];
function adjust(){
  const values=specs.map((spec,i)=>{
    const v=Number(id('input'+i).value);
    id('val'+i).textContent=v;
    return v;
  });
  const [peak,duration,jerk,...curve]=values;
  classify(features(peak,duration,jerk,curve));
}
function fillInputs(){
  const f=fixture(id('scenario').selectedIndex);
  const vals=[f.peak,f.duration,f.jerk,...f.curve];
  id('inputs').replaceChildren();
  specs.forEach(([title,max,step],i)=>{
    const row=document.createElement('label');
    row.textContent=title+' · ';
    const output=document.createElement('span');
    output.id='val'+i;
    output.textContent=+vals[i].toFixed(1);
    const input=document.createElement('input');
    input.id='input'+i; input.type='range';input.min=0;input.max=max;input.step=step;
    input.value=vals[i];input.style.cssText='width:100%;accent-color:#66ded0';
    input.oninput=adjust;
    row.append(output,input);id('inputs').append(row);
  });
}
id('scenario').onchange=()=>{fillInputs();if(network)classify(fixture(id('scenario').selectedIndex));};
id('replay').onclick=()=>{fillInputs();classify(fixture(id('scenario').selectedIndex));};

id('test').onclick=()=>classify(fixture(0),'Motion demo');
function speedCurve(t){
  const selected=[-1000,1000,2000].map(offset=>speeds.filter(v=>Math.abs(v.t-t-offset)<=750)
    .sort((a,b)=>Math.abs(a.t-t-offset)-Math.abs(b.t-t-offset))[0]);
  return selected.every(Boolean) && selected[0].t<selected[1].t && selected[1].t<selected[2].t?
    selected.map(v=>v.speed):null;
}
function motion(event){
  const a=event.acceleration,r=event.rotationRate;
  if(!armed || !a || ![a.x,a.y,a.z].every(Number.isFinite))return;
  const now=Date.now(),g=Math.hypot(a.x,a.y,a.z)/9.81;
  lastSample=now;
  const rotation=r?[r.alpha,r.beta,r.gamma]:null;
  samples.push({t:performance.now(),wall:now,g,r:rotation?.every(Number.isFinite)?rotation:null});
  samples=samples.filter(v=>v.wall>=now-4000);
  if(trigger!==null)return;
  id('sensor').textContent='Monitoring · '+g.toFixed(1)+' g · speed '+(speeds.length?'sampled':'unavailable');
  if(g<1.2 || job)return;
  trigger=now;
  id('sensor').textContent='Collecting impact window…';
  windowTimer=setTimeout(()=>{
    const t=trigger;
    trigger=null;
    if(!armed || job)return;
    const rows=samples.filter(v=>v.wall>=t-150 && v.wall<=t+550);
    if(rows.length<3){
      disarm();id('sensor').textContent='Too few samples · precautionary verification';begin('Phone motion');return;
    }
    classify(extract(rows,speedCurve(t)),'Phone motion');
  },2400);
}
function disarm(){
  clearTimeout(windowTimer);trigger=null;samples=[];speeds=[];
  if(watch!==null)navigator.geolocation.clearWatch(watch);
  watch=null;
  armed=false;window.removeEventListener('devicemotion',motion);
  id('arm').textContent='Enable sensor';id('sensor').textContent='Sensor off';
}
id('arm').onclick=async()=>{
  if(armed)return disarm();
  try{
    if(!isSecureContext || !window.DeviceMotionEvent)throw Error();
    if(DeviceMotionEvent.requestPermission && await DeviceMotionEvent.requestPermission()!=='granted')throw Error();
    armed=true;lastSample=0;id('arm').textContent='Disable sensor';
    id('sensor').textContent='Waiting for motion data…';
    window.addEventListener('devicemotion',motion);
    if(navigator.geolocation)watch=navigator.geolocation.watchPosition(pos=>{
      if(armed && Number.isFinite(pos.coords.speed) && pos.coords.speed>=0){
        speeds.push({t:pos.timestamp,speed:pos.coords.speed}); speeds=speeds.slice(-50);
      }
    },()=>{speeds=[];},{enableHighAccuracy:true,maximumAge:0});
  }catch{id('sensor').textContent='Sensor unavailable. Check HTTPS and permissions or use Test impact.';}
};
setInterval(()=>{if(armed && Date.now()-lastSample>3000)id('sensor').textContent='No recent sensor readings. Use manual SOS.';},3000);
id('gps').onclick=()=>{
  const out=id('location');
  if(!navigator.geolocation)return out.textContent='GPS unavailable. Use a secure connection.';
  out.textContent='Locating…';
  navigator.geolocation.getCurrentPosition(({coords:c})=>out.textContent=c.latitude.toFixed(5)+', '+c.longitude.toFixed(5)+' ± '+Math.round(c.accuracy)+' m',
    ()=>out.textContent='Position unavailable. Check permissions and GPS.',{timeout:12000,enableHighAccuracy:true});
};
if('serviceWorker' in navigator && isSecureContext){
  navigator.serviceWorker.register('/sos-worker.js',{scope:'/mobile'}).then(()=>navigator.serviceWorker.ready)
    .then(()=>id('cache').textContent='Mobile screen and classifier cached · Can reopen offline')
    .catch(()=>id('cache').textContent='Offline cache failed. Keep this screen open.');
}
if(job)id('specialist').value=job.packet.required_specialist;
window.addEventListener('online',()=>{nextCheck=0;tick();});
window.addEventListener('DOMContentLoaded',loadNetwork);
setInterval(tick,300);tick();
</script></body></html>"""
