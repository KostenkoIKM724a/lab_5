"""Автоматичні тести GUI та індивідуального варіанта 9."""
import csv
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import lab_05_gui as gui
from lab_04_main import Environment


class GuiVariant9Tests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("930x680+60+40")
        self.app = gui.SmartHomeApp(self.root)
        self.root.update()

    def tearDown(self):
        self.root.destroy()
        Environment._instance = None

    def test_variant9_has_7_sensors_and_3_smart(self):
        rows = [self.app.tree.item(row, "values") for row in self.app.tree.get_children()]
        self.assertEqual(len(rows), 7)
        self.assertEqual(sum(r[4] == "smart" for r in rows), 3)
        self.assertEqual(self.app.temp_var.get(), "19.5")
        self.assertEqual(self.app.freq_var.get(), "3")

    def test_rightclick_chooses_row_under_pointer_not_old_selection(self):
        tree = self.app.tree
        first, second = tree.get_children()[:2]
        tree.selection_set(first)
        self.root.update()
        bbox = tree.bbox(second)
        self.assertTrue(bbox, "Другий рядок Treeview повинен бути видимий")
        event = SimpleNamespace(y=bbox[1] + bbox[3] // 2, x_root=100, y_root=100)
        with patch.object(self.app.context_menu, "tk_popup"):
            self.app._on_right_click(event)
        self.assertEqual(self.app._menu_target, second)
        self.assertEqual(tree.selection()[0], second)

    def test_context_info_shows_clicked_sensor(self):
        row = self.app.tree.get_children()[1]
        self.app._menu_target = row
        with patch.object(gui.messagebox, "showinfo") as show:
            self.app.context_info()
        self.assertIn("Kitchen", show.call_args.args[1])

    def test_context_edit_addresses_target_row(self):
        row = self.app.tree.get_children()[2]
        self.app._menu_target = row
        with patch.object(self.app, "open_sensor_dialog") as open_dialog:
            self.app.context_edit()
        open_dialog.assert_called_once_with(row)
        self.app.update_sensor(row, "Office", "50.1234", "30.5678", "smart")
        self.assertEqual(self.app.tree.item(row, "values")[1:], ("Office", "50.1234", "30.5678", "smart"))

    def test_context_delete_removes_only_clicked_row(self):
        rows = self.app.tree.get_children()
        self.app._menu_target = rows[3]
        self.app.context_delete()
        self.assertFalse(self.app.tree.exists(rows[3]))
        self.assertTrue(self.app.tree.exists(rows[0]))
        self.assertEqual(len(self.app.tree.get_children()), 6)

    def test_invalid_sensor_coordinates_rejected(self):
        with self.assertRaises(ValueError):
            gui.validate_sensor("Bad", "90.5", "30", "smart")
        with self.assertRaises(ValueError):
            gui.validate_sensor("", "50", "30", "standard")

    def test_invalid_frequency_rejected(self):
        with self.assertRaises(ValueError):
            gui.validate_settings("19.5", "48", "101300", "2026-11-01T00:00", "2026-11-02T00:00", "7")

    def test_full_simulation_creates_511_csv_readings_and_hub_stats(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir) / "sensor_data"
            summary_file = Path(temp_dir) / "simulation_summary.json"
            with patch.object(gui, "DATA_DIR", data_dir), patch.object(gui, "SUMMARY_FILE", summary_file):
                summary = self.app.run_simulation_core()
                self.assertEqual(summary["sensors"], 7)
                self.assertEqual(summary["steps"], 73)
                self.assertEqual(summary["central_hub"]["readings_total"], 511)
                self.assertTrue(summary_file.exists())
                files = list(data_dir.glob("sensor_*.csv"))
                self.assertEqual(len(files), 7)
                for path in files:
                    with path.open(encoding="utf-8", newline="") as handle:
                        self.assertEqual(len(list(csv.DictReader(handle))), 73)

    def test_edit_dialog_is_modal_and_prefilled(self):
        row = self.app.tree.get_children()[0]
        dialog = self.app.open_sensor_dialog(row)
        self.root.update()
        self.assertEqual(dialog.grab_current(), dialog)
        entry_values = [w.get() for w in dialog.winfo_children() if isinstance(w, ttk.Entry)]
        # ttk imported only by gui; check original name and coordinates in controls
        self.assertIn("LivingRoom", entry_values)
        dialog.destroy()


if __name__ == "__main__":
    unittest.main()
