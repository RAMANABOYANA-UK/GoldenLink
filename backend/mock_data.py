# backend/mock_data.py

HOSPITALS = {
    "H1": {
        "name": "Victoria Trauma Center",
        "lat": 12.9634, "lon": 77.5870,
        "beds": 4, "specialists": ["neuro", "ortho", "general"],
        "trauma_level": 1
    },
    "H2": {
        "name": "Manipal Emergency Hospital",
        "lat": 12.9592, "lon": 77.6450,
        "beds": 0, "specialists": ["general"],
        "trauma_level": 2
    },
    "H3": {
        "name": "St. John's Trauma Unit",
        "lat": 12.9285, "lon": 77.6233,
        "beds": 7, "specialists": ["neuro", "cardio", "general"],
        "trauma_level": 1
    },
    "H4": {
        "name": "Rural Highway PHC",
        "lat": 13.0350, "lon": 77.5200,
        "beds": 1, "specialists": ["general"],
        "trauma_level": 3
    }
}

AMBULANCES = {
    "A1": {"lat": 12.9716, "lon": 77.5946, "available": True, "type": "ALS"},
    "A2": {"lat": 12.9352, "lon": 77.6245, "available": True, "type": "BLS"},
    "A3": {"lat": 13.0100, "lon": 77.5500, "available": False, "type": "ALS"},
    "A4": {"lat": 12.9500, "lon": 77.6000, "available": True, "type": "ALS"},
}

# Coordinates for road nodes so frontend can draw paths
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

ROAD_GRAPH = {
    "crash_site": {"junction_1": 2.0},
    "junction_1": {"crash_site": 2.0, "junction_2": 3.5, "H1": 4.0, "H4": 8.0},
    "junction_2": {"junction_1": 3.5, "H2": 2.0, "H3": 3.0},
    "H1": {"junction_1": 4.0},
    "H2": {"junction_2": 2.0},
    "H3": {"junction_2": 3.0},
    "H4": {"junction_1": 8.0},
    "A1_pos": {"junction_1": 3.0},
    "A2_pos": {"junction_2": 1.5},
    "A4_pos": {"junction_1": 2.5},
}