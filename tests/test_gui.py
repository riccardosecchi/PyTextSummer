from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gemini_latex_gui import STYLE_SHEET, MainWindow, SettingsDialog, load_api_keys


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE_SHEET)

    def test_keyring_payload_is_loaded(self) -> None:
        with patch("gemini_latex_gui.keyring.get_password", return_value=json.dumps(["a", "b"])):
            self.assertEqual(load_api_keys(), ("a", "b"))

    def test_initial_and_selected_file_states(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=()):
            window = MainWindow()
        self.assertFalse(window.process_button.isEnabled())

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "documento.pdf"
            with pymupdf.open() as document:
                document.new_page()
                document.save(pdf_path)
            window._set_file(str(pdf_path))

        self.assertTrue(window.process_button.isEnabled())
        self.assertIsNotNone(window.input_file)
        window.close()

    def test_agy_checkbox_switches_authentication_controls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = QSettings(str(Path(directory) / "settings.ini"), QSettings.Format.IniFormat)
            dialog = SettingsDialog(
                None,
                ("key",),
                "api",
                "gemini-3.6-flash",
                "gemini-3.6-flash-high",
                settings,
            )
            self.assertTrue(dialog.key_list.isEnabled())
            self.assertTrue(dialog.agy_login_button.isHidden())

            dialog.agy_backend.setChecked(True)
            self.assertFalse(dialog.key_list.isEnabled())
            self.assertFalse(dialog.agy_model_input.isHidden())
            dialog.close()


if __name__ == "__main__":
    unittest.main()
