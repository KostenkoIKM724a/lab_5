"""Лабораторна робота №4 - симулятор кліматичних IoT-сенсорів.
Варіант 9: 7 сенсорів, 24 години, кожні 20 хв, патерн Observer (CentralHub).
"""

import configparser
import csv
import json
import math
import random
import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Callable


@dataclass
class SensorReading:
    """Показники сенсора у певний момент часу."""
    timestamp: str
    temperature: float
    humidity: int
    pressure: int
    alert: bool = False


class Environment:
    """Спільне середовище для всіх датчиків (патерн Singleton)."""
    _instance = None

    def __new__(cls, base_temp=20.0, base_hum=50, base_pres=101000):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, base_temp=20.0, base_hum=50, base_pres=101000):
        if getattr(self, "_initialized", False):
            return
        self.base_temp = float(base_temp)
        self.base_hum = int(base_hum)
        self.base_pres = int(base_pres)
        self._t_drift = 0.0
        self._h_drift = 0.0
        self._p_drift = 0.0
        self._initialized = True

    def get_conditions(self, timestamp: datetime) -> tuple[float, int, int]:
        hour = timestamp.hour + timestamp.minute / 60

        # Плавний випадковий дрейф кліматичних параметрів.
        self._t_drift = 0.90 * self._t_drift + random.gauss(0, 0.4)
        self._h_drift = 0.85 * self._h_drift + random.gauss(0, 1.2)
        self._p_drift = 0.98 * self._p_drift + random.gauss(0, 5.0)
        self._p_drift = max(-1500, min(1500, self._p_drift))

        temperature_wave = 6.0 * (
            0.85 * math.cos(2 * math.pi * (hour - 15) / 24)
            + 0.15 * math.cos(2 * math.pi * (hour - 15) / 12)
        )
        humidity_wave = 15.0 * math.cos(2 * math.pi * (hour - 5) / 24)
        pressure_wave = 30.0 * math.cos(2 * math.pi * hour / 12)

        temp = self.base_temp + temperature_wave + self._t_drift
        humidity = self.base_hum + humidity_wave + self._h_drift
        pressure = self.base_pres + pressure_wave + self._p_drift
        return round(temp, 1), int(max(0, min(100, humidity))), int(pressure)


class AbstractSensor(ABC):
    """Абстрактний датчик та видавець повідомлень для Observer."""
    def __init__(
        self, lat: float, lon: float, name: str | None = None,
        env: Environment | None = None, output_dir: Path | str = "sensor_data",
    ):
        self._id = secrets.token_hex(4)
        self._name = name or f"Sensor-{self._id}"
        self._lat = float(lat)
        self._lon = float(lon)
        self.env = env if env is not None else Environment()
        self._observers: list[Callable[["AbstractSensor", SensorReading], None]] = []
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.csv_filepath = self.output_dir / f"sensor_{self._id}.csv"
        self._init_csv()

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def coordinates(self) -> tuple[float, float]:
        return self._lat, self._lon

    def subscribe(self, callback: Callable[["AbstractSensor", SensorReading], None]) -> None:
        """Підписує спостерігача; той отримуватиме нові показники."""
        if callback not in self._observers:
            self._observers.append(callback)

    def unsubscribe(self, callback: Callable[["AbstractSensor", SensorReading], None]) -> None:
        """Відписує спостерігача."""
        if callback in self._observers:
            self._observers.remove(callback)

    def _notify(self, reading: SensorReading) -> None:
        for callback in tuple(self._observers):
            callback(self, reading)

    @abstractmethod
    def _init_csv(self) -> None:
        pass

    @abstractmethod
    def read(self, timestamp: datetime) -> SensorReading:
        pass

    @abstractmethod
    def save(self, reading: SensorReading) -> None:
        pass

    def __str__(self):
        return f"Сенсор '{self.name}' ({self._lat}, {self._lon})"

    def __repr__(self):
        return f"<{self.__class__.__name__} id={self.id} name={self.name}>"


class StandardClimateSensor(AbstractSensor):
    """Базовий сенсор: зчитування, сповіщення хабу та CSV."""
    def _init_csv(self) -> None:
        with self.csv_filepath.open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow(["timestamp", "temperature", "humidity", "pressure"])

    def read(self, timestamp: datetime) -> SensorReading:
        temp, hum, pres = self.env.get_conditions(timestamp)
        reading = SensorReading(timestamp.isoformat(timespec="minutes"), temp, hum, pres)
        self._notify(reading)
        return reading

    def save(self, reading: SensorReading) -> None:
        with self.csv_filepath.open("a", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow([
                reading.timestamp, reading.temperature, reading.humidity, reading.pressure
            ])


class SmartAlertSensor(StandardClimateSensor):
    """Датчик із додатковим визначенням температурних аномалій."""
    def _init_csv(self) -> None:
        with self.csv_filepath.open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow([
                "timestamp", "temperature", "humidity", "pressure", "alert"
            ])

    def read(self, timestamp: datetime) -> SensorReading:
        # super().read() вже сповіщає CentralHub про показники.
        reading = super().read(timestamp)
        reading.alert = reading.temperature > 26.0 or reading.temperature < 18.0
        return reading

    def save(self, reading: SensorReading) -> None:
        with self.csv_filepath.open("a", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow([
                reading.timestamp, reading.temperature, reading.humidity,
                reading.pressure, "YES" if reading.alert else "NO"
            ])


class CentralHub:
    """Observer: отримує повідомлення від сенсорів та узагальнює температуру."""
    def __init__(self):
        self.readings: list[dict] = []

    def on_reading(self, sensor: AbstractSensor, reading: SensorReading) -> None:
        self.readings.append({
            "sensor_id": sensor.id,
            "sensor_name": sensor.name,
            "timestamp": reading.timestamp,
            "temperature": reading.temperature,
        })

    def get_statistics(self) -> dict:
        temperatures = [item["temperature"] for item in self.readings]
        if not temperatures:
            raise ValueError("Центральний хаб не отримав жодного вимірювання")
        return {
            "readings_total": len(temperatures),
            "temperature_avg": round(mean(temperatures), 2),
            "temperature_min": min(temperatures),
            "temperature_max": max(temperatures),
        }

    def print_statistics(self) -> None:
        stats = self.get_statistics()
        print("\nПідсумок CentralHub (Observer):")
        print(f"Отримано повідомлень: {stats['readings_total']}")
        print(f"Середня температура: {stats['temperature_avg']:.2f} °C")
        print(f"Мінімальна температура: {stats['temperature_min']:.1f} °C")
        print(f"Максимальна температура: {stats['temperature_max']:.1f} °C")


def simulate(
    sensors: list[AbstractSensor], start_dt: datetime, end_dt: datetime,
    step_minutes: int,
) -> int:
    """Поліморфно зчитує й зберігає показники кожного датчика."""
    if step_minutes <= 0 or end_dt < start_dt:
        raise ValueError("Некоректний часовий інтервал симуляції")
    print("\nЗапуск симуляції...")
    current = start_dt
    steps = 0
    while current <= end_dt:
        for sensor in sensors:
            reading = sensor.read(current)   # повідомлення для CentralHub при read()
            sensor.save(reading)
        current += timedelta(minutes=step_minutes)
        steps += 1
    print(f"Симуляція завершена. Виконано {steps} кроків.")
    return steps


def main() -> None:
    print("=== Об'єктно-орієнтований симулятор сенсорів ===")
    base_dir = Path(__file__).resolve().parent
    config = configparser.ConfigParser()
    if not config.read(base_dir / "config.ini", encoding="utf-8"):
        raise FileNotFoundError("Не знайдено config.ini")

    random.seed(config.getint("simulation", "random_seed", fallback=2026))
    env = Environment(
        base_temp=config.getfloat("environment", "base_temperature"),
        base_hum=config.getint("environment", "base_humidity"),
        base_pres=config.getint("environment", "base_pressure"),
    )
    start_dt = datetime.fromisoformat(config.get("simulation", "start"))
    end_dt = datetime.fromisoformat(config.get("simulation", "end"))
    freq = config.getint("simulation", "frequency")
    if freq <= 0 or 60 % freq:
        raise ValueError("Частота повинна бути додатним дільником 60")
    step_minutes = 60 // freq
    if end_dt <= start_dt:
        raise ValueError("Дата завершення має бути пізніше за початок")

    data_dir = base_dir / "sensor_data"
    data_dir.mkdir(exist_ok=True)
    for previous in data_dir.glob("sensor_*.csv"):
        previous.unlink()

    hub = CentralHub()
    sensors: list[AbstractSensor] = []
    print("\nІніціалізація сенсорів:")
    for section in config.sections():
        if not section.startswith("sensor"):
            continue
        sensor_type = config.get(section, "type", fallback="standard").strip().lower()
        sensor_class = {"smart": SmartAlertSensor, "standard": StandardClimateSensor}.get(sensor_type)
        if sensor_class is None:
            raise ValueError(f"Невідомий тип сенсора: {sensor_type}")
        sensor = sensor_class(
            name=config.get(section, "name"),
            lat=config.getfloat(section, "lat"),
            lon=config.getfloat(section, "lon"),
            env=env,
            output_dir=data_dir,
        )
        sensor.subscribe(hub.on_reading)
        sensors.append(sensor)
        print(f"Створено: {repr(sensor)} -> {sensor}")

    if not sensors:
        raise ValueError("У конфігурації немає сенсорів")
    print(f"\nУсього сенсорів у пулі: {len(sensors)}")
    steps = simulate(sensors, start_dt, end_dt, step_minutes)
    hub.print_statistics()
    summary = {
        "variant": 9,
        "steps": steps,
        "sensors": len(sensors),
        "settings": {
            "base_temperature": env.base_temp,
            "base_humidity": env.base_hum,
            "base_pressure": env.base_pres,
            "start": start_dt.isoformat(timespec="minutes"),
            "end": end_dt.isoformat(timespec="minutes"),
            "frequency_per_hour": freq,
        },
        "central_hub": hub.get_statistics(),
        "sensor_files": [
            {
                "id": sensor.id,
                "name": sensor.name,
                "type": sensor.__class__.__name__,
                "path": str(sensor.csv_filepath.relative_to(base_dir)),
            }
            for sensor in sensors
        ],
    }
    with (base_dir / "simulation_summary.json").open("w", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2)
    print("\nГотово. Дані згруповані у директорії 'sensor_data/'.")
    print("Підсумок: simulation_summary.json")


if __name__ == "__main__":
    main()
