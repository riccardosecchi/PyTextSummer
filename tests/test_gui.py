from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PyQt6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gemini_latex_gui import STYLE_SHEET, MainWindow, load_api_keys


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


if __name__ == "__main__":
    unittest.main()
