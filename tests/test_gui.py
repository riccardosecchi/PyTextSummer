from __future__ import annotations

import json
import multiprocessing
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QScrollArea

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from gemini_latex_gui import (
    MainWindow,
    SettingsDialog,
    apply_style_sheet,
    build_style_sheet,
    load_api_keys,
)


def _wait_for_cancellation(connection) -> None:
    connection.send(("progress", "Operazione di prova", 10))
    time.sleep(30)


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        apply_style_sheet(cls.app)

    def test_keyring_payload_is_loaded(self) -> None:
        with patch("gemini_latex_gui.keyring.get_password", return_value=json.dumps(["a", "b"])):
            self.assertEqual(load_api_keys(), ("a", "b"))

    def test_initial_and_selected_file_states(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=()):
            window = MainWindow()
        window.show()
        self.app.processEvents()
        self.assertFalse(window.process_button.isEnabled())
        self.assertFalse(window.log.isVisible())
        self.assertTrue(window.activity_hint.isVisible())
        self.assertIn("inviato al servizio Google", window.privacy_note.text())
        self.assertIsInstance(window.centralWidget(), QScrollArea)

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "documento.pdf"
            with pymupdf.open() as document:
                document.new_page()
                document.save(pdf_path)
            window._set_file(str(pdf_path))

        self.assertTrue(window.process_button.isEnabled())
        self.assertIsNotNone(window.input_file)
        self.assertTrue(window.log.isVisible())
        self.assertFalse(window.activity_hint.isVisible())
        window.close()

    def test_progress_exposes_text_and_accessible_status(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=()):
            window = MainWindow()
        self.assertTrue(window.progress.isTextVisible())
        self.assertTrue(window.status.accessibleName())

        window._on_progress("Generazione in corso", 42)

        self.assertEqual(window.progress.value(), 42)
        self.assertEqual(window.progress.accessibleDescription(), "Generazione in corso")
        self.assertEqual(window.status.accessibleDescription(), "Generazione in corso")
        window.close()

    def test_drop_zone_is_a_keyboard_button(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=()):
            window = MainWindow()
        self.assertIsInstance(window.drop_zone, QPushButton)
        self.assertTrue(window.drop_zone.accessibleName())
        self.assertTrue(window.drop_zone.accessibleDescription())
        clicked = QSignalSpy(window.drop_zone.clicked)
        with patch("gemini_latex_gui.QFileDialog.getOpenFileName", return_value=("", "")):
            window.drop_zone.setFocus()
            QTest.keyClick(window.drop_zone, Qt.Key.Key_Space)
        self.assertEqual(len(clicked), 1)
        window.close()

    def test_typography_and_theme_follow_semantic_roles(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=()):
            window = MainWindow()
        labels = {label.text(): label for label in window.findChildren(QLabel)}
        self.assertGreater(
            labels["SummarizePy"].font().pointSizeF(),
            labels["Cartella di output"].font().pointSizeF(),
        )
        logo = next(
            label for label in labels.values() if label.accessibleName() == "Logo SummarizePy"
        )
        self.assertFalse(logo.pixmap().isNull())
        self.assertNotIn("font-size", build_style_sheet(True))
        self.assertNotIn("border-color: palette(mid)", build_style_sheet(True))
        self.assertNotIn("solid palette(mid)", build_style_sheet(True))
        self.assertNotIn("\n    color: palette(mid);", build_style_sheet(True))
        self.assertIn("placeholder-text-color: #57606a", build_style_sheet(False))
        self.assertNotEqual(build_style_sheet(True), build_style_sheet(False))
        window.close()

    def test_theme_application_uses_the_requested_scheme(self) -> None:
        try:
            apply_style_sheet(self.app, Qt.ColorScheme.Dark)
            self.assertIn("#14253d", self.app.styleSheet())

            apply_style_sheet(self.app, Qt.ColorScheme.Light)
            self.assertIn("#ddf4ff", self.app.styleSheet())
        finally:
            apply_style_sheet(self.app)

    def test_worker_start_failures_restore_the_ui(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=("key",)):
            window = MainWindow()
        with tempfile.TemporaryDirectory() as directory:
            window.input_file = Path(directory) / "documento.pdf"
            window.output_input.setText(directory)
            with (
                patch("multiprocessing.process.BaseProcess.start", side_effect=OSError("stop")),
                patch("gemini_latex_gui.QMessageBox.critical"),
            ):
                window._start_processing()
        self.assertIsNone(window.worker_process)
        self.assertIn("avviare", window.status.text())
        window.close()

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
            with patch("multiprocessing.process.BaseProcess.start", side_effect=OSError("stop")):
                dialog._verify_and_save()
        self.assertIsNone(dialog.verification_process)
        self.assertIn("avviare", dialog.status.text())
        dialog.close()

    def test_processing_can_be_terminated(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=("key",)):
            window = MainWindow()
        context = multiprocessing.get_context("spawn")
        receive_pipe, send_pipe = context.Pipe(duplex=False)
        process = context.Process(target=_wait_for_cancellation, args=(send_pipe,), daemon=True)
        process.start()
        send_pipe.close()
        window.input_file = Path("documento.pdf")
        window.worker_pipe = receive_pipe
        window.worker_process = process
        window._set_busy(True)

        window._cancel_processing()

        self.assertFalse(process.is_alive())
        self.assertIsNone(window.worker_process)
        self.assertFalse(window.cancel_process_button.isVisible())
        self.assertIn("interrotta", window.status.text().lower())
        window.close()

    def test_processing_process_reports_failure_and_restores_ui(self) -> None:
        with patch("gemini_latex_gui.load_api_keys", return_value=("key",)):
            window = MainWindow()
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "vuoto.pdf"
            with pymupdf.open() as document:
                document.new_page()
                document.save(pdf_path)
            window.input_file = pdf_path
            window.output_input.setText(directory)
            window.app_settings = QSettings(
                str(Path(directory) / "main-window.ini"), QSettings.Format.IniFormat
            )
            with patch("gemini_latex_gui.QMessageBox.critical"):
                window._start_processing()
                deadline = time.monotonic() + 10
                while window.worker_process and time.monotonic() < deadline:
                    self.app.processEvents()
                    QTest.qWait(20)

        self.assertIsNone(window.worker_process)
        self.assertTrue(window.process_button.isEnabled())
        self.assertIn("testo", window.status.text().lower())
        window.close()

    def test_key_verification_can_be_terminated(self) -> None:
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
            context = multiprocessing.get_context("spawn")
            receive_pipe, send_pipe = context.Pipe(duplex=False)
            process = context.Process(
                target=_wait_for_cancellation,
                args=(send_pipe,),
                daemon=True,
            )
            process.start()
            send_pipe.close()
            dialog.verification_pipe = receive_pipe
            dialog.verification_process = process
            dialog._set_verification_busy(True)

            dialog._cancel_verification()

            self.assertFalse(process.is_alive())
            self.assertIsNone(dialog.verification_process)
            self.assertEqual(dialog.cancel_button.text(), "Annulla")
            self.assertIn("interrotta", dialog.status.text().lower())
            dialog.close()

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
            self.assertFalse(dialog.remove_button.isEnabled())

            dialog.key_list.setCurrentRow(0)
            self.assertTrue(dialog.remove_button.isEnabled())

            dialog.agy_backend.setChecked(True)
            self.assertFalse(dialog.key_list.isEnabled())
            self.assertFalse(dialog.agy_model_input.isHidden())
            dialog.close()


if __name__ == "__main__":
    unittest.main()
