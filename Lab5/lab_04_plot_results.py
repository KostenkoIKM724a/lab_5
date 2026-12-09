"""Візуалізація CSV-файлів сенсорів (3 графіки за методичкою)."""
import csv
import json
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates


def plot_results():
    root = Path(__file__).resolve().parent
    data_dir = root / "sensor_data"
    files = sorted(data_dir.glob("sensor_*.csv"))
    if not files:
        print("Не знайдено CSV-файлів. Спочатку запустіть lab_04_main.py.")
        return

    labels = {}
    summary_path = root / "simulation_summary.json"
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        labels = {s["id"]: s["name"] for s in summary.get("sensor_files", [])}

    fig, axes = plt.subplots(3, 1, figsize=(13.5, 11), sharex=True)
    alert_legend_added = False
    for path in files:
        sid = path.stem.replace("sensor_", "")
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        time = [datetime.fromisoformat(r["timestamp"]) for r in rows]
        temp = [float(r["temperature"]) for r in rows]
        hum = [int(r["humidity"]) for r in rows]
        pressure = [int(r["pressure"]) for r in rows]
        alert = [r.get("alert", "NO") == "YES" for r in rows]
        label = f"{labels.get(sid, sid)} ({sid})"
        axes[0].plot(time, temp, label=label, alpha=.8, linewidth=1.3)
        axes[1].plot(time, hum, label=label, alpha=.8, linewidth=1.3)
        axes[2].plot(time, pressure, label=label, alpha=.8, linewidth=1.3)
        if any(alert):
            ax_times = [t for t, a in zip(time, alert) if a]
            ax_temps = [v for v, a in zip(temp, alert) if a]
            axes[0].scatter(
                ax_times, ax_temps, color="red", marker="x", s=33, zorder=5,
                label="Аномалія (Smart Alert)" if not alert_legend_added else None,
            )
            alert_legend_added = True

    for ax, title in zip(axes, ["Температура, °C", "Вологість, %", "Атмосферний тиск, Па"]):
        ax.set_title(title, fontsize=11)
        ax.grid(True, alpha=.65)
        ax.legend(loc="center left", bbox_to_anchor=(1, 0.5), fontsize=7)
    axes[-1].ticklabel_format(style="plain", axis="y", useOffset=False)
    axes[-1].xaxis.set_major_locator(mdates.HourLocator(interval=8))
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d.%m %H:%M"))
    axes[-1].set_xlabel("Час")
    fig.autofmt_xdate(rotation=20, ha="right")
    fig.tight_layout(rect=(0, 0, .86, 1))
    outfile = root / "sim_results_variant9.png"
    fig.savefig(outfile, dpi=170)
    print(f"Графік збережено: {outfile.name}")
    plt.close(fig)


if __name__ == "__main__":
    plot_results()
