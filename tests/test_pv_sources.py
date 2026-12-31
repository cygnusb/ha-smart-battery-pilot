"""The Energy dashboard's solar sources, before and since Home Assistant 2027.1."""

from smart_battery_pilot.pv_sources import _solar_sources


def test_solar_sources_before_2027_1():
    prefs = {
        "energy_sources": [
            {"type": "grid", "stat_energy_from": "sensor.grid"},
            {
                "type": "solar",
                "stat_energy_from": "sensor.pv",
                "config_entry_solar_forecast": ["a"],
            },
        ],
        "device_consumption": [],
    }
    assert _solar_sources(prefs) == [prefs["energy_sources"][1]]


def test_solar_sources_since_2027_1():
    prefs = {
        "sources": [
            {"resource": "electricity", "type": "meter", "stat_energy_from": "sensor.grid"},
            {
                "resource": "electricity",
                "type": "production",
                "stat_energy_from": "sensor.pv",
                "config_entry_solar_forecast": ["a"],
            },
            {"resource": "electricity", "type": "storage", "stat_energy_from": "sensor.out"},
        ],
        "devices": [],
        "fixed_costs": [],
    }
    assert _solar_sources(prefs) == [prefs["sources"][1]]


def test_no_preferences_no_solar_sources():
    assert _solar_sources({}) == []
