"""Тести варіанта 9: Observer, Singleton, сенсори та CSV."""
import csv
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from lab_04_main import (
    CentralHub, Environment, SensorReading, SmartAlertSensor,
    StandardClimateSensor, simulate,
)


class FixedEnvironment:
    def __init__(self, temperature=20.0):
        self.temperature = temperature

    def get_conditions(self, timestamp):
        return self.temperature, 55, 101300


class SensorTests(unittest.TestCase):
    def test_singleton(self):
        Environment._instance = None
        self.addCleanup(setattr, Environment, "_instance", None)
        a = Environment(19.5, 48, 101300)
        b = Environment(99, 99, 99999)
        self.assertIs(a, b)
        self.assertEqual(a.base_temp, 19.5)

    def test_hub_temperature_summary(self):
        hub = CentralHub()
        sensor = type("TestSensor", (), {"id": "a", "name": "Test"})()
        for temp in (17.0, 20.0, 23.0):
            hub.on_reading(sensor, SensorReading("2026-11-01T00:00", temp, 50, 101300))
        self.assertEqual(hub.get_statistics(), {
            "readings_total": 3,
            "temperature_avg": 20.0,
            "temperature_min": 17.0,
            "temperature_max": 23.0,
        })

    def test_observer_notified_on_every_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = StandardClimateSensor(50.4, 30.5, "Test", env=FixedEnvironment(), output_dir=tmp)
            hub = CentralHub()
            sensor.subscribe(hub.on_reading)
            sensor.subscribe(hub.on_reading)  # дублікати підписки не створюються
            sensor.read(datetime(2026, 11, 1))
            sensor.read(datetime(2026, 11, 1, 0, 20))
            self.assertEqual(hub.get_statistics()["readings_total"], 2)
            sensor.unsubscribe(hub.on_reading)
            sensor.read(datetime(2026, 11, 1, 0, 40))
            self.assertEqual(hub.get_statistics()["readings_total"], 2)

    def test_smart_sensor_alert_and_hub(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = SmartAlertSensor(50.4, 30.5, "Test", env=FixedEnvironment(17.5), output_dir=tmp)
            hub = CentralHub()
            sensor.subscribe(hub.on_reading)
            reading = sensor.read(datetime(2026, 11, 1))
            self.assertTrue(reading.alert)
            sensor.save(reading)
            self.assertEqual(hub.get_statistics()["readings_total"], 1)
            with Path(sensor.csv_filepath).open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(rows[0]["alert"], "YES")

    def test_standard_sensor_has_no_alert_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = StandardClimateSensor(50.4, 30.5, "Test", env=FixedEnvironment(), output_dir=tmp)
            sensor.save(sensor.read(datetime(2026, 11, 1)))
            with Path(sensor.csv_filepath).open(newline="", encoding="utf-8") as file:
                reader = csv.DictReader(file)
                self.assertNotIn("alert", reader.fieldnames)
                self.assertEqual(len(list(reader)), 1)

    def test_simulation_sends_every_measurement_to_hub(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensors = [
                StandardClimateSensor(50, 30, "A", env=FixedEnvironment(), output_dir=tmp),
                SmartAlertSensor(50, 30, "B", env=FixedEnvironment(27), output_dir=tmp),
            ]
            hub = CentralHub()
            for sensor in sensors:
                sensor.subscribe(hub.on_reading)
            steps = simulate(sensors, datetime(2026, 11, 1), datetime(2026, 11, 1, 1), 20)
            self.assertEqual(steps, 4)
            self.assertEqual(hub.get_statistics()["readings_total"], 8)

    def test_empty_hub_rejected(self):
        with self.assertRaises(ValueError):
            CentralHub().get_statistics()


if __name__ == "__main__":
    unittest.main()
