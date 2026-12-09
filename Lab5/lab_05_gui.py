"""ЛР №5 - GUI симулятора «Розумний будинок», варіант 9.

Контекстне меню (Observer залишається з лабораторної №4):
права кнопка по рядку -> Інформація, Редагувати, Видалити.
"""

import configparser
import json
import math
import random
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from lab_04_main import (
    AbstractSensor,
    CentralHub,
    Environment,
    SmartAlertSensor,
    StandardClimateSensor,
    simulate,
)
from lab_04_plot_results import plot_results

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "sensor_data"
CONFIG_FILE = ROOT_DIR / "config.ini"
SUMMARY_FILE = ROOT_DIR / "simulation_summary.json"
GRAPH_FILE = ROOT_DIR / "sim_results_variant9.png"


def validate_sensor(name: str, latitude: str, longitude: str, sensor_type: str):
    """Повертає нормалізовані значення сенсора або викликає ValueError."""
    name = name.strip()
    if not name:
        raise ValueError("Вкажіть назву сенсора.")
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (ValueError, TypeError) as exc:
        raise ValueError("Широта й довгота повинні бути числами.") from exc
    if not math.isfinite(lat) or not -90 <= lat <= 90:
        raise ValueError("Широта повинна бути від -90 до 90.")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("Довгота повинна бути від -180 до 180.")
    if sensor_type not in ("standard", "smart"):
        raise ValueError("Тип сенсора повинен бути standard або smart.")
    return name, f"{lat:.4f}", f"{lon:.4f}", sensor_type


def validate_settings(temp: str, humidity: str, pressure: str,
                      start: str, end: str, frequency: str):
    """Перевіряє параметри моделювання, використовуючи правила ЛР №4."""
    try:
        base_temp = float(temp)
        base_humidity = int(humidity)
        base_pressure = int(pressure)
        start_dt = datetime.fromisoformat(start)
        end_dt = datetime.fromisoformat(end)
        freq = int(frequency)
    except (ValueError, TypeError) as exc:
        raise ValueError("Перевірте числа, дату й час у параметрах симуляції.") from exc

    if not math.isfinite(base_temp) or not -80 <= base_temp <= 80:
        raise ValueError("Температура повинна бути в межах від -80 до 80 °C.")
    if not 0 <= base_humidity <= 100:
        raise ValueError("Вологість повинна бути від 0 до 100 %.")
    if not 80000 <= base_pressure <= 120000:
        raise ValueError("Атмосферний тиск повинен бути від 80000 до 120000 Па.")
    if end_dt <= start_dt:
        raise ValueError("Дата завершення має бути пізніше за початок.")
    if not (1 <= freq <= 60) or 60 % freq != 0:
        raise ValueError("Частота повинна бути додатним дільником 60 (1, 2, 3, 4, 5, 6...).")
    total_steps = int((end_dt - start_dt).total_seconds() // (3600 / freq)) + 1
    if total_steps > 10000:
        raise ValueError("Завелика кількість кроків. Зменште інтервал або частоту.")
    return base_temp, base_humidity, base_pressure, start_dt, end_dt, freq


class SmartHomeApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title('Система моделювання "Розумний будинок" - ЛР №5')
        self.root.geometry("930x680")
        self.root.minsize(810, 580)
        self._menu_target: str | None = None
        self._last_run_current = False
        self.last_summary: dict | None = None
        self._config = configparser.ConfigParser()
        if not self._config.read(CONFIG_FILE, encoding="utf-8"):
            raise FileNotFoundError(f"Не знайдено файл {CONFIG_FILE.name}")

        self._create_environment_frame()
        self._create_simulation_frame()
        self._create_sensor_frame()
        self._create_control_frame()
        self._load_sensors_from_config()
        self._create_context_menu()

    def _create_environment_frame(self):
        cfg = self._config
        frame = ttk.LabelFrame(self.root, text="Параметри середовища")
        frame.pack(fill=tk.X, padx=10, pady=(8, 4))
        self.temp_var = tk.StringVar(value=cfg.get("environment", "base_temperature"))
        self.hum_var = tk.StringVar(value=cfg.get("environment", "base_humidity"))
        self.press_var = tk.StringVar(value=cfg.get("environment", "base_pressure"))
        entries = (
            ("Базова температура (°C):", self.temp_var, 10),
            ("Базова вологість (%):", self.hum_var, 9),
            ("Базовий тиск (Па):", self.press_var, 12),
        )
        for idx, (caption, variable, width) in enumerate(entries):
            ttk.Label(frame, text=caption).grid(row=0, column=idx * 2, padx=(9, 3), pady=9, sticky="w")
            ttk.Entry(frame, textvariable=variable, width=width).grid(
                row=0, column=idx * 2 + 1, padx=(0, 9), pady=9, sticky="w"
            )

    def _create_simulation_frame(self):
        cfg = self._config
        frame = ttk.LabelFrame(self.root, text="Параметри симуляції")
        frame.pack(fill=tk.X, padx=10, pady=4)
        self.start_var = tk.StringVar(value=cfg.get("simulation", "start"))
        self.end_var = tk.StringVar(value=cfg.get("simulation", "end"))
        self.freq_var = tk.StringVar(value=cfg.get("simulation", "frequency"))
        ttk.Label(frame, text="Початок (YYYY-MM-DDTHH:MM):").grid(row=0, column=0, padx=9, pady=7, sticky="w")
        ttk.Entry(frame, textvariable=self.start_var, width=20).grid(row=0, column=1, padx=3, pady=7, sticky="w")
        ttk.Label(frame, text="Кінець:").grid(row=0, column=2, padx=9, pady=7, sticky="w")
        ttk.Entry(frame, textvariable=self.end_var, width=20).grid(row=0, column=3, padx=3, pady=7, sticky="w")
        ttk.Label(frame, text="Частота (разів/год):").grid(row=1, column=0, padx=9, pady=7, sticky="w")
        ttk.Entry(frame, textvariable=self.freq_var, width=9).grid(row=1, column=1, padx=3, pady=7, sticky="w")

    def _create_sensor_frame(self):
        frame = ttk.LabelFrame(self.root, text="Перелік сенсорів")
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)
        table_area = ttk.Frame(frame)
        table_area.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=7, pady=(8, 2))
        columns = ("id", "name", "lat", "lon", "type")
        self.tree = ttk.Treeview(table_area, columns=columns, show="headings", selectmode="browse", height=11)
        for key, text, width in (
            ("id", "ID", 115), ("name", "Назва", 180), ("lat", "Широта", 140),
            ("lon", "Довгота", 140), ("type", "Тип сенсора", 145),
        ):
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, minwidth=75, anchor="center", stretch=True)
        scrollbar = ttk.Scrollbar(table_area, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        actions = ttk.Frame(frame)
        actions.pack(fill=tk.X, padx=7, pady=(5, 8))
        ttk.Button(actions, text="Додати сенсор", command=lambda: self.open_sensor_dialog()).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(actions, text="Видалити обраний", command=self.delete_selected_sensor).pack(side=tk.LEFT)

    def _create_control_frame(self):
        frame = ttk.Frame(self.root)
        frame.pack(fill=tk.X, padx=13, pady=(8, 12))
        ttk.Button(frame, text="Згенерувати дані", command=self.run_simulation).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
        )
        ttk.Button(frame, text="Показати графіки", command=self.show_plots).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0)
        )

    def _load_sensors_from_config(self):
        for section in self._config.sections():
            if section.startswith("sensor"):
                self.add_sensor(
                    self._config.get(section, "name"),
                    self._config.get(section, "lat"),
                    self._config.get(section, "lon"),
                    self._config.get(section, "type", fallback="standard"),
                )

    def add_sensor(self, name, latitude, longitude, sensor_type="standard") -> str:
        values = validate_sensor(name, latitude, longitude, sensor_type)
        item = self.tree.insert("", tk.END, values=("-", *values))
        self._last_run_current = False
        return item

    def update_sensor(self, item: str, name, latitude, longitude, sensor_type):
        if not self.tree.exists(item):
            raise ValueError("Сенсор не знайдено.")
        values = validate_sensor(name, latitude, longitude, sensor_type)
        # Після редагування ідентифікатор файлу буде новим при наступній генерації.
        self.tree.item(item, values=("-", *values))
        self._last_run_current = False

    def delete_sensor(self, item: str):
        if self.tree.exists(item):
            self.tree.delete(item)
            self._last_run_current = False

    def delete_selected_sensor(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Увага", "Оберіть сенсор у таблиці.", parent=self.root)
            return
        self.delete_sensor(selected[0])

    def open_sensor_dialog(self, item: str | None = None):
        is_edit = item is not None
        if is_edit and not self.tree.exists(item):
            return None
        values = self.tree.item(item, "values") if is_edit else ("-", "", "50.4500", "30.5200", "standard")
        dialog = tk.Toplevel(self.root)
        dialog.title("Редагувати сенсор" if is_edit else "Додати сенсор")
        dialog.geometry("335x230")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.grid_columnconfigure(1, weight=1)

        name_var = tk.StringVar(value=values[1])
        lat_var = tk.StringVar(value=values[2])
        lon_var = tk.StringVar(value=values[3])
        type_var = tk.StringVar(value=values[4])
        for row_idx, (caption, var) in enumerate((
            ("Назва:", name_var), ("Широта:", lat_var), ("Довгота:", lon_var),
        )):
            ttk.Label(dialog, text=caption).grid(row=row_idx, column=0, sticky="w", padx=12, pady=(11 if row_idx == 0 else 6, 3))
            ttk.Entry(dialog, textvariable=var, width=26).grid(
                row=row_idx, column=1, sticky="ew", padx=(2, 13), pady=(11 if row_idx == 0 else 6, 3)
            )
        ttk.Label(dialog, text="Тип:").grid(row=3, column=0, sticky="w", padx=12, pady=8)
        ttk.Combobox(dialog, textvariable=type_var, values=("standard", "smart"),
                     state="readonly", width=23).grid(row=3, column=1, sticky="ew", padx=(2, 13), pady=8)

        def save():
            try:
                if is_edit:
                    self.update_sensor(item, name_var.get(), lat_var.get(), lon_var.get(), type_var.get())
                else:
                    self.add_sensor(name_var.get(), lat_var.get(), lon_var.get(), type_var.get())
            except ValueError as exc:
                messagebox.showerror("Помилка вводу", str(exc), parent=dialog)
                return
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, pady=12)
        ttk.Button(buttons, text="Зберегти", command=save).pack(side=tk.LEFT, padx=6)
        ttk.Button(buttons, text="Скасувати", command=dialog.destroy).pack(side=tk.LEFT, padx=6)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        return dialog

    # Індивідуальний варіант 9: контекстне меню за правим кліком.
    def _create_context_menu(self):
        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="Інформація", command=self.context_info)
        self.context_menu.add_command(label="Редагувати", command=self.context_edit)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Видалити", command=self.context_delete)
        self.tree.bind("<Button-3>", self._on_right_click)
        self.tree.bind("<Button-2>", self._on_right_click)  # macOS (залежить від миші)

    def _on_right_click(self, event):
        # identify_row() - саме рядок під курсором, а не колишнє виділення.
        row = self.tree.identify_row(event.y)
        if not row:
            self._menu_target = None
            return
        self._menu_target = row
        self.tree.selection_set(row)
        self.tree.focus(row)
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def _target_values(self):
        item = self._menu_target
        if item is None or not self.tree.exists(item):
            return None
        return item, self.tree.item(item, "values")

    def context_info(self):
        record = self._target_values()
        if record is None:
            return
        _, values = record
        text = (f"Назва: {values[1]}\nID: {values[0]}\n"
                f"Широта: {values[2]}\nДовгота: {values[3]}\nТип: {values[4]}")
        messagebox.showinfo("Інформація про сенсор", text, parent=self.root)

    def context_edit(self):
        record = self._target_values()
        if record is not None:
            self.open_sensor_dialog(record[0])

    def context_delete(self):
        record = self._target_values()
        if record is not None:
            self.delete_sensor(record[0])
            self._menu_target = None

    def _sensor_rows(self):
        rows = []
        for item in self.tree.get_children():
            vals = self.tree.item(item, "values")
            values = validate_sensor(vals[1], vals[2], vals[3], vals[4])
            rows.append((item, *values))
        if not rows:
            raise ValueError("Додайте хоча б один сенсор.")
        return rows

    def run_simulation_core(self) -> dict:
        """Логіка кнопки без messagebox, доступна для автоматичних тестів."""
        base_temp, base_hum, base_pres, start, end, frequency = validate_settings(
            self.temp_var.get(), self.hum_var.get(), self.press_var.get(),
            self.start_var.get(), self.end_var.get(), self.freq_var.get(),
        )
        rows = self._sensor_rows()  # спершу валідація, потім очищення файлів
        self._last_run_current = False
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        for old_file in DATA_DIR.glob("sensor_*.csv"):
            old_file.unlink()

        # Новий запуск - новий спільний стан середовища (один Singleton на симуляцію).
        Environment._instance = None
        env = Environment(base_temp, base_hum, base_pres)
        random.seed(self._config.getint("simulation", "random_seed", fallback=2026))
        hub = CentralHub()
        sensors: list[AbstractSensor] = []
        for item, name, lat, lon, kind in rows:
            cls = SmartAlertSensor if kind == "smart" else StandardClimateSensor
            sensor = cls(float(lat), float(lon), name=name, env=env, output_dir=DATA_DIR)
            sensor.subscribe(hub.on_reading)
            sensors.append(sensor)
            self.tree.item(item, values=(sensor.id, name, lat, lon, kind))

        steps = simulate(sensors, start, end, 60 // frequency)
        stats = hub.get_statistics()
        hub.print_statistics()
        summary = {
            "lab": 5,
            "variant": 9,
            "steps": steps,
            "sensors": len(sensors),
            "settings": {
                "base_temperature": base_temp,
                "base_humidity": base_hum,
                "base_pressure": base_pres,
                "start": start.isoformat(timespec="minutes"),
                "end": end.isoformat(timespec="minutes"),
                "frequency_per_hour": frequency,
            },
            "central_hub": stats,
            "sensor_files": [
                {
                    "id": s.id, "name": s.name, "type": s.__class__.__name__,
                    "path": f"sensor_data/{s.csv_filepath.name}",
                }
                for s in sensors
            ],
        }
        SUMMARY_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        self.last_summary = summary
        self._last_run_current = True
        return summary

    def run_simulation(self):
        try:
            summary = self.run_simulation_core()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Помилка", str(exc), parent=self.root)
            return
        stats = summary["central_hub"]
        messagebox.showinfo(
            "Симуляцію завершено",
            f"Згенеровано дані для {summary['sensors']} сенсорів.\n"
            f"Кроків: {summary['steps']}\n"
            f"Повідомлень CentralHub: {stats['readings_total']}\n"
            f"Середня температура: {stats['temperature_avg']:.2f} °C\n"
            f"Мінімальна: {stats['temperature_min']:.1f} °C\n"
            f"Максимальна: {stats['temperature_max']:.1f} °C",
            parent=self.root,
        )

    def show_plots(self):
        if not self._last_run_current:
            messagebox.showwarning(
                "Увага", "Спочатку згенеруйте дані для поточних сенсорів.", parent=self.root
            )
            return
        try:
            plot_results()  # скрипт з ЛР №4: три графіки + мітки аномалій
            if not GRAPH_FILE.is_file():
                raise FileNotFoundError("Графік не було створено.")
            from PIL import Image, ImageTk
            image = Image.open(GRAPH_FILE)
            image.thumbnail((1040, 760))
            viewer = tk.Toplevel(self.root)
            viewer.title("Результати моделювання - температура, вологість, тиск")
            viewer.geometry(f"{image.width + 20}x{image.height + 20}")
            photo = ImageTk.PhotoImage(image)
            label = ttk.Label(viewer, image=photo)
            label.image = photo
            label.pack(padx=10, pady=10)
        except (OSError, RuntimeError) as exc:
            messagebox.showerror("Помилка графіка", str(exc), parent=self.root)


def main():
    root = tk.Tk()
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    app = SmartHomeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
