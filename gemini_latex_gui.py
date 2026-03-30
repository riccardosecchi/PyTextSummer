#!/usr/bin/env python3
"""
LangChain PDF Summarizer - GUI
==============================
Interfaccia grafica per il summarizer professionale LangChain.

Features:
- PyMuPDF4LLM per estrazione ottimale
- LangChain REFINE per summarization iterativa
- Gemini come backend
- Output .txt con codice LaTeX
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import fitz
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSettings
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QFont, QFontDatabase
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from langchain_summarizer import LangChainSummarizer, Settings
import google.generativeai as genai


# =============================================================================
# DESIGN TOKENS
# =============================================================================

# Typography
_FONT = '"Inter", "SF Pro Display", "Segoe UI", "Helvetica Neue", sans-serif'
_FONT_MONO = '"JetBrains Mono", "SF Mono", "Consolas", monospace'

# Colors — Dark theme with blue primary
_BG = "#0F1419"
_SURFACE = "#1A2028"
_SURFACE_ALT = "#222830"
_BORDER = "#2D333B"
_BORDER_SUBTLE = "#262C34"

_TEXT = "#E6E8EB"
_TEXT_SECONDARY = "#9198A1"
_TEXT_MUTED = "#7D8590"

_PRIMARY = "#4493F8"
_PRIMARY_HOVER = "#388BF2"
_PRIMARY_PRESSED = "#2A7AE4"
_PRIMARY_MUTED = "rgba(68,147,248,0.12)"

_SUCCESS = "#3FB950"
_SUCCESS_HOVER = "#2EA043"
_SUCCESS_PRESSED = "#238636"
_SUCCESS_MUTED = "rgba(63,185,80,0.12)"
_ERROR = "#F85149"
_ERROR_MUTED = "rgba(248,81,73,0.12)"
_WARNING = "#D29922"

# Layout
_RADIUS_SM = "4px"
_RADIUS = "8px"
_RADIUS_LG = "12px"


# =============================================================================
# WORKER THREAD
# =============================================================================


class ProcessingThread(QThread):
    """Thread per elaborazione in background."""

    progress = pyqtSignal(str, int)
    finished_ok = pyqtSignal(str, dict)
    finished_error = pyqtSignal(str)

    def __init__(self, input_file: Path, output_dir: Path, settings: Settings, api_keys: list[str] | None = None, create_pdf: bool = False):
        super().__init__()
        self.input_file = input_file
        self.output_dir = output_dir
        self.settings = settings
        self.api_keys = api_keys or []
        self.create_pdf = create_pdf

    def run(self):
        try:
            def progress_callback(msg: str, pct: int):
                self.progress.emit(msg, pct)

            summarizer = LangChainSummarizer(
                settings=self.settings,
                progress_callback=progress_callback,
                api_keys=self.api_keys
            )

            output_path, stats = summarizer.process(self.input_file, self.output_dir)

            # Se richiesto, compila il LaTeX in PDF
            if self.create_pdf:
                latex_path = stats.get("output_files", {}).get("latex_txt")
                if latex_path:
                    from pathlib import Path as P
                    latex_content = P(latex_path).read_text(encoding="utf-8")
                    filename = self.input_file.stem + "_riassunto"

                    success, result = summarizer.compile_latex_to_pdf(
                        latex_content,
                        self.output_dir,
                        filename
                    )

                    if success:
                        stats["output_files"]["pdf"] = result
                        output_path = result  # Il PDF diventa l'output principale
                    else:
                        # Compilation failed, add error to stats
                        stats["pdf_error"] = result

            self.finished_ok.emit(output_path, stats)

        except Exception as e:
            import traceback
            self.finished_error.emit(f"{str(e)}\n\n{traceback.format_exc()}")



# =============================================================================
# DROP ZONE
# =============================================================================


class DropZone(QFrame):
    file_dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setMinimumHeight(180)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_idle_style()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.icon_label = QLabel("PDF")
        self.icon_label.setFont(QFont("Inter", 28, QFont.Weight.Bold))
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setStyleSheet(
            f"color: {_TEXT_MUTED}; border: none; background: transparent;"
        )
        layout.addWidget(self.icon_label)

        layout.addSpacing(4)

        self.text_label = QLabel("Trascina qui un PDF oppure clicca per selezionare")
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text_label.setWordWrap(True)
        self.text_label.setStyleSheet(
            f"color: {_TEXT_SECONDARY}; font-size: 14px; border: none; background: transparent;"
        )
        layout.addWidget(self.text_label)

    def _set_idle_style(self):
        self.setStyleSheet(f"""
            DropZone {{
                border: 2px dashed {_BORDER};
                border-radius: {_RADIUS_LG};
                background: {_SURFACE};
            }}
            DropZone:hover {{
                border-color: {_PRIMARY};
                background: {_SURFACE_ALT};
            }}
        """)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setStyleSheet(f"""
                DropZone {{
                    border: 2px solid {_PRIMARY};
                    border-radius: {_RADIUS_LG};
                    background: {_PRIMARY_MUTED};
                }}
            """)

    def dragLeaveEvent(self, event):
        self._set_idle_style()

    def dropEvent(self, event: QDropEvent):
        self._set_idle_style()
        if event.mimeData().urls():
            self.file_dropped.emit(event.mimeData().urls()[0].toLocalFile())

    def mousePressEvent(self, event):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleziona PDF", "", "PDF (*.pdf)"
        )
        if path:
            self.file_dropped.emit(path)

    def set_file(self, filename: str):
        self.icon_label.setText("OK")
        self.icon_label.setStyleSheet(
            f"color: {_SUCCESS}; border: none; background: transparent;"
        )
        self.text_label.setText(filename)
        self.text_label.setStyleSheet(
            f"color: {_TEXT}; font-size: 14px; border: none; background: transparent;"
        )

    def reset(self):
        self.icon_label.setText("PDF")
        self.icon_label.setStyleSheet(
            f"color: {_TEXT_MUTED}; border: none; background: transparent;"
        )
        self.text_label.setText("Trascina qui un PDF oppure clicca per selezionare")
        self.text_label.setStyleSheet(
            f"color: {_TEXT_SECONDARY}; font-size: 14px; border: none; background: transparent;"
        )


# =============================================================================
# SETTINGS DIALOG
# =============================================================================


class SettingsDialog(QDialog):
    """Dialog per configurazione API con supporto multi-chiave."""

    MAX_API_KEYS = 10

    def __init__(self, parent, settings, app_settings):
        super().__init__(parent)
        self.settings = settings
        self.app_settings = app_settings
        self.api_key_rows = []  # List of (widget, input, status_label, remove_btn)

        self.setWindowTitle("Impostazioni API")
        self.setMinimumSize(560, 480)
        self.setMaximumSize(680, 680)
        self.setModal(True)

        self._setup_ui()
        self._apply_theme()
        self._load_existing_keys()

    def _apply_theme(self):
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {_BG};
            }}
            QLabel {{
                color: {_TEXT};
                font-family: {_FONT};
            }}
            QLineEdit {{
                background-color: {_SURFACE};
                border: 1px solid {_BORDER};
                border-radius: {_RADIUS};
                padding: 10px 12px;
                color: {_TEXT};
                font-size: 13px;
                font-family: {_FONT};
            }}
            QLineEdit:focus {{
                border: 2px solid {_PRIMARY};
            }}
            QPushButton {{
                background-color: {_PRIMARY};
                color: white;
                border: none;
                border-radius: {_RADIUS};
                padding: 10px 16px;
                font-size: 13px;
                font-weight: 600;
                font-family: {_FONT};
            }}
            QPushButton:hover {{
                background-color: {_PRIMARY_HOVER};
            }}
            QPushButton:pressed {{
                background-color: {_PRIMARY_PRESSED};
            }}
            QPushButton:disabled {{
                background-color: {_SURFACE_ALT};
                color: {_TEXT_MUTED};
            }}
            QScrollArea {{
                border: none;
                background: transparent;
            }}
        """)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        # Title
        title = QLabel("Configurazione Gemini API")
        title.setFont(QFont("Inter", 16, QFont.Weight.DemiBold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Info label
        info = QLabel(
            "Aggiungi fino a 10 API key per la rotazione automatica "
            "in caso di rate limiting."
        )
        info.setStyleSheet(f"color: {_TEXT_SECONDARY}; font-size: 13px;")
        info.setWordWrap(True)
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(info)

        layout.addSpacing(4)

        # API Keys section header
        keys_header = QHBoxLayout()
        keys_label = QLabel("API Keys")
        keys_label.setFont(QFont("Inter", 13, QFont.Weight.DemiBold))
        keys_header.addWidget(keys_label)
        keys_header.addStretch()

        self.add_key_btn = QPushButton("+ Aggiungi")
        self.add_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_key_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {_SURFACE_ALT};
                padding: 6px 14px;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {_BORDER};
            }}
            QPushButton:pressed {{
                background-color: {_BORDER_SUBTLE};
            }}
            QPushButton:disabled {{
                background-color: {_SURFACE};
                color: {_TEXT_MUTED};
            }}
        """)
        self.add_key_btn.clicked.connect(self._add_api_key_row)
        keys_header.addWidget(self.add_key_btn)
        layout.addLayout(keys_header)

        # Scrollable area for API keys
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(200)
        scroll.setStyleSheet(f"""
            QScrollArea {{
                background: {_SURFACE};
                border: 1px solid {_BORDER_SUBTLE};
                border-radius: {_RADIUS};
            }}
        """)

        self.keys_container = QWidget()
        self.keys_layout = QVBoxLayout(self.keys_container)
        self.keys_layout.setSpacing(8)
        self.keys_layout.setContentsMargins(10, 10, 10, 10)
        self.keys_layout.addStretch()

        scroll.setWidget(self.keys_container)
        layout.addWidget(scroll)

        layout.addSpacing(4)

        # Model section
        model_row = QHBoxLayout()
        model_label = QLabel("Modello")
        model_label.setFont(QFont("Inter", 13))
        model_label.setFixedWidth(70)
        model_row.addWidget(model_label)

        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("es. gemini-2.0-flash, gemini-1.5-pro")
        self.model_input.setText(self.settings.model_name)
        self.model_input.setFixedHeight(44)
        model_row.addWidget(self.model_input)
        layout.addLayout(model_row)

        layout.addStretch()

        # Status label
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setFont(QFont("Inter", 12))
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(24)
        layout.addWidget(self.status_label)

        # Buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        cancel_btn = QPushButton("Annulla")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {_SURFACE_ALT};
                color: {_TEXT};
            }}
            QPushButton:hover {{
                background-color: {_BORDER};
            }}
            QPushButton:pressed {{
                background-color: {_BORDER_SUBTLE};
            }}
        """)
        cancel_btn.setFixedHeight(44)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        self.connect_btn = QPushButton("Testa e salva")
        self.connect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.connect_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {_SUCCESS};
                color: white;
            }}
            QPushButton:hover {{
                background-color: {_SUCCESS_HOVER};
            }}
            QPushButton:pressed {{
                background-color: {_SUCCESS_PRESSED};
            }}
        """)
        self.connect_btn.setFixedHeight(44)
        self.connect_btn.clicked.connect(self._test_and_save_all)
        btn_row.addWidget(self.connect_btn)

        layout.addLayout(btn_row)

    def _add_api_key_row(self, initial_value=""):
        """Add a new API key input row."""
        # Fix: clicked signal passes bool, convert to empty string
        if not isinstance(initial_value, str):
            initial_value = ""

        if len(self.api_key_rows) >= self.MAX_API_KEYS:
            self.status_label.setText(f"Massimo {self.MAX_API_KEYS} API key consentite")
            self.status_label.setStyleSheet(f"color: {_ERROR};")
            return

        row_num = len(self.api_key_rows) + 1

        row_widget = QWidget()
        row_widget.setStyleSheet(f"background: {_SURFACE_ALT}; border-radius: {_RADIUS};")
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(10, 6, 10, 6)
        row_layout.setSpacing(8)

        # Key number label
        num_label = QLabel(f"#{row_num}")
        num_label.setFixedWidth(28)
        num_label.setStyleSheet(f"color: {_TEXT_MUTED}; font-weight: bold;")
        row_layout.addWidget(num_label)

        # Input field
        key_input = QLineEdit()
        key_input.setPlaceholderText(f"API key {row_num}")
        key_input.setEchoMode(QLineEdit.EchoMode.Password)
        key_input.setText(initial_value)
        key_input.setFixedHeight(44)
        row_layout.addWidget(key_input)

        # Status indicator
        status_lbl = QLabel("--")
        status_lbl.setFixedWidth(28)
        status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status_lbl.setStyleSheet(f"color: {_TEXT_MUTED};")
        row_layout.addWidget(status_lbl)

        # Remove button
        remove_btn = QPushButton("x")
        remove_btn.setFixedSize(44, 44)
        remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {_ERROR};
                font-size: 14px;
                font-weight: bold;
                border-radius: {_RADIUS};
            }}
            QPushButton:hover {{
                background: {_ERROR_MUTED};
            }}
            QPushButton:pressed {{
                background: rgba(248,81,73,0.20);
            }}
        """)
        remove_btn.clicked.connect(lambda: self._remove_api_key_row(row_widget))
        row_layout.addWidget(remove_btn)

        # Store reference
        self.api_key_rows.append((row_widget, key_input, status_lbl, num_label))

        # Insert before the stretch
        self.keys_layout.insertWidget(self.keys_layout.count() - 1, row_widget)

        self._update_row_numbers()
        self._update_add_button()

    def _remove_api_key_row(self, row_widget):
        """Remove an API key row."""
        for i, (widget, _, _, _) in enumerate(self.api_key_rows):
            if widget == row_widget:
                self.api_key_rows.pop(i)
                widget.deleteLater()
                break

        self._update_row_numbers()
        self._update_add_button()

    def _update_row_numbers(self):
        """Update the row numbers after add/remove."""
        for i, (_, _, _, num_label) in enumerate(self.api_key_rows):
            num_label.setText(f"#{i + 1}")

    def _update_add_button(self):
        """Enable/disable add button based on count."""
        count = len(self.api_key_rows)
        self.add_key_btn.setEnabled(count < self.MAX_API_KEYS)
        self.add_key_btn.setText(f"+ Aggiungi ({count}/{self.MAX_API_KEYS})")

    def _load_existing_keys(self):
        """Load existing API keys from settings."""
        # Try to load multiple keys first (new format)
        keys_json = self.app_settings.value("api_keys", "")
        if keys_json:
            try:
                import json
                keys = json.loads(keys_json)
                for key in keys:
                    if key.strip():
                        self._add_api_key_row(key)
            except:
                pass

        # Fallback: load single key (old format)
        if not self.api_key_rows:
            single_key = self.app_settings.value("api_key", "")
            if single_key:
                self._add_api_key_row(single_key)

        # Always have at least one row
        if not self.api_key_rows:
            self._add_api_key_row()

        self._update_add_button()

    def _test_and_save_all(self):
        """Test all API keys and save working ones."""
        model = self.model_input.text().strip() or "gemini-2.0-flash"

        # Collect all non-empty keys
        keys_to_test = []
        for widget, key_input, status_lbl, _ in self.api_key_rows:
            key = key_input.text().strip()
            if key:
                keys_to_test.append((key, status_lbl))
                status_lbl.setText("..")
                status_lbl.setStyleSheet(f"color: {_TEXT_MUTED};")

        if not keys_to_test:
            self.status_label.setText("Inserisci almeno una API key")
            self.status_label.setStyleSheet(f"color: {_ERROR};")
            return

        self.connect_btn.setEnabled(False)
        self.connect_btn.setText("Verifica in corso...")
        self.status_label.setText(f"Verifica {len(keys_to_test)} API key...")
        self.status_label.setStyleSheet(f"color: {_TEXT_SECONDARY};")
        QApplication.processEvents()

        valid_keys = []
        failed_count = 0

        for i, (key, status_lbl) in enumerate(keys_to_test):
            self.status_label.setText(f"Test API key {i + 1}/{len(keys_to_test)}...")
            QApplication.processEvents()

            try:
                genai.configure(api_key=key)
                test_model = genai.GenerativeModel(model)
                response = test_model.generate_content(
                    "OK",
                    generation_config=genai.GenerationConfig(max_output_tokens=5, temperature=0)
                )

                if response and response.text:
                    status_lbl.setText("OK")
                    status_lbl.setStyleSheet(f"color: {_SUCCESS}; font-weight: bold;")
                    valid_keys.append(key)
                else:
                    raise Exception("Empty response")

            except Exception as e:
                status_lbl.setText("NO")
                status_lbl.setStyleSheet(f"color: {_ERROR}; font-weight: bold;")
                failed_count += 1

        # Save results
        if valid_keys:
            import json
            self.app_settings.setValue("api_keys", json.dumps(valid_keys))
            self.app_settings.setValue("model", model)
            # Also save first key for backward compatibility
            self.app_settings.setValue("api_key", valid_keys[0])
            self.settings.gemini_api_key = valid_keys[0]
            self.settings.model_name = model

            if failed_count > 0:
                self.status_label.setText(
                    f"{len(valid_keys)} funzionanti, {failed_count} non valide"
                )
                self.status_label.setStyleSheet(f"color: {_WARNING};")
            else:
                self.status_label.setText(
                    f"Tutte le {len(valid_keys)} API key funzionanti"
                )
                self.status_label.setStyleSheet(f"color: {_SUCCESS};")

            from PyQt6.QtCore import QTimer
            QTimer.singleShot(1200, self.accept)
        else:
            self.status_label.setText(
                f"Tutte le {failed_count} API key non valide"
            )
            self.status_label.setStyleSheet(f"color: {_ERROR};")

        self.connect_btn.setEnabled(True)
        self.connect_btn.setText("Testa e salva")




# =============================================================================
# MAIN WINDOW
# =============================================================================


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.input_file: Path | None = None
        self.output_dir = Path.home() / "Desktop"
        self.worker = None

        # App settings storage
        self.app_settings = QSettings("PyTextSummer", "PyTextSummer")
        self._load_saved_settings()

        self.setWindowTitle("PyTextSummer")
        self.setMinimumSize(860, 700)
        self._setup_ui()
        self._apply_theme()

    def _load_saved_settings(self):
        """Load saved API key and model from QSettings."""
        # Load multiple keys (new format)
        self.api_keys = []
        keys_json = self.app_settings.value("api_keys", "")
        if keys_json:
            try:
                import json
                self.api_keys = json.loads(keys_json)
            except:
                pass

        # Fallback to single key
        saved_key = self.app_settings.value("api_key", "")
        saved_model = self.app_settings.value("model", "gemini-2.0-flash")

        if saved_key:
            self.settings.gemini_api_key = saved_key
            if not self.api_keys:
                self.api_keys = [saved_key]
        if saved_model:
            self.settings.model_name = saved_model


    def _apply_theme(self):
        self.setStyleSheet(f"""
            QMainWindow {{
                background-color: {_BG};
            }}
            QWidget {{
                background-color: transparent;
                color: {_TEXT};
                font-family: {_FONT};
            }}
            QLabel {{
                color: {_TEXT};
                font-family: {_FONT};
            }}
            QLineEdit {{
                background-color: {_SURFACE};
                border: 1px solid {_BORDER};
                border-radius: {_RADIUS};
                padding: 10px 14px;
                color: {_TEXT};
                font-size: 13px;
                font-family: {_FONT};
                selection-background-color: {_PRIMARY};
            }}
            QLineEdit:focus {{
                border: 2px solid {_PRIMARY};
            }}
            QPushButton {{
                background-color: {_PRIMARY};
                color: white;
                border: none;
                border-radius: {_RADIUS};
                padding: 12px 24px;
                font-size: 14px;
                font-weight: 600;
                font-family: {_FONT};
            }}
            QPushButton:hover {{
                background-color: {_PRIMARY_HOVER};
            }}
            QPushButton:pressed {{
                background-color: {_PRIMARY_PRESSED};
            }}
            QPushButton:disabled {{
                background-color: {_SURFACE_ALT};
                color: {_TEXT_MUTED};
            }}
            QTextEdit {{
                background-color: {_SURFACE};
                border: 1px solid {_BORDER};
                border-radius: {_RADIUS};
                padding: 12px;
                color: {_TEXT_SECONDARY};
                font-family: {_FONT_MONO};
                font-size: 12px;
                selection-background-color: {_PRIMARY};
            }}
            QProgressBar {{
                background-color: {_SURFACE};
                border: none;
                border-radius: {_RADIUS_SM};
                height: 8px;
                text-align: center;
                color: transparent;
            }}
            QProgressBar::chunk {{
                background-color: {_PRIMARY};
                border-radius: {_RADIUS_SM};
            }}
        """)

    def _setup_ui(self):
        # Create scroll area for safe viewport
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.setCentralWidget(scroll)

        # Main container inside scroll
        container = QWidget()
        scroll.setWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(48, 32, 48, 32)
        layout.setSpacing(20)

        # ===== HEADER =====
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)

        # Left: title + subtitle
        title_block = QVBoxLayout()
        title_block.setSpacing(2)

        title = QLabel("PyTextSummer")
        title.setFont(QFont("Inter", 22, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {_TEXT};")
        title_block.addWidget(title)

        subtitle = QLabel("PDF summarizer — PyMuPDF4LLM + LangChain + Gemini")
        subtitle.setStyleSheet(f"color: {_TEXT_MUTED}; font-size: 13px;")
        title_block.addWidget(subtitle)

        header.addLayout(title_block)
        header.addStretch()

        # Right: settings button
        self.settings_btn = QPushButton("Impostazioni")
        self.settings_btn.setFixedHeight(44)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                border: 1px solid {_BORDER};
                border-radius: {_RADIUS};
                color: {_TEXT_SECONDARY};
                padding: 0 16px;
                font-size: 13px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {_SURFACE};
                border-color: {_PRIMARY};
                color: {_TEXT};
            }}
            QPushButton:pressed {{
                background-color: {_SURFACE_ALT};
            }}
        """)
        self.settings_btn.clicked.connect(self._open_settings)
        header.addWidget(self.settings_btn, alignment=Qt.AlignmentFlag.AlignTop)

        layout.addLayout(header)

        # Divider
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background-color: {_BORDER_SUBTLE};")
        layout.addWidget(divider)

        # ===== DROP ZONE =====
        self.drop_zone = DropZone()
        self.drop_zone.file_dropped.connect(self._set_file)
        layout.addWidget(self.drop_zone)

        # ===== FILE INFO ROW =====
        file_row = QHBoxLayout()
        file_row.setContentsMargins(0, 0, 0, 0)
        self.file_label = QLabel("Nessun file selezionato")
        self.file_label.setStyleSheet(f"color: {_TEXT_MUTED}; font-size: 13px;")
        self.file_label.setFixedHeight(44)
        file_row.addWidget(self.file_label)

        self.clear_btn = QPushButton("Rimuovi")
        self.clear_btn.setFixedHeight(44)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {_ERROR};
                font-size: 12px;
                font-weight: 500;
                padding: 0 12px;
                border-radius: {_RADIUS};
            }}
            QPushButton:hover {{
                background: {_ERROR_MUTED};
            }}
            QPushButton:pressed {{
                background: rgba(248,81,73,0.20);
            }}
        """)
        self.clear_btn.clicked.connect(self._clear_file)
        self.clear_btn.hide()
        file_row.addWidget(self.clear_btn)
        layout.addLayout(file_row)

        # ===== OUTPUT DESTINATION =====
        dest_label = QLabel("Cartella di output")
        dest_label.setFont(QFont("Inter", 13, QFont.Weight.DemiBold))
        dest_label.setFixedHeight(20)
        layout.addWidget(dest_label)

        dest_row = QHBoxLayout()
        dest_row.setSpacing(8)
        self.dest_entry = QLineEdit(str(self.output_dir))
        self.dest_entry.setFixedHeight(44)
        dest_row.addWidget(self.dest_entry)

        browse_btn = QPushButton("Sfoglia")
        browse_btn.setFixedSize(100, 44)
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {_SURFACE_ALT};
                color: {_TEXT};
                font-weight: 500;
            }}
            QPushButton:hover {{
                background-color: {_BORDER};
            }}
            QPushButton:pressed {{
                background-color: {_BORDER_SUBTLE};
            }}
        """)
        browse_btn.clicked.connect(self._select_output)
        dest_row.addWidget(browse_btn)
        layout.addLayout(dest_row)

        # ===== CREA PDF CHECKBOX =====
        self.create_pdf_checkbox = QCheckBox("Compila LaTeX in PDF automaticamente")
        self.create_pdf_checkbox.setStyleSheet(f"""
            QCheckBox {{
                color: {_TEXT};
                font-size: 13px;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 20px;
                height: 20px;
                border-radius: {_RADIUS_SM};
            }}
            QCheckBox::indicator:unchecked {{
                border: 2px solid {_BORDER};
                background: transparent;
            }}
            QCheckBox::indicator:unchecked:hover {{
                border-color: {_TEXT_MUTED};
            }}
            QCheckBox::indicator:checked {{
                border: 2px solid {_PRIMARY};
                background: {_PRIMARY};
            }}
        """)
        self.create_pdf_checkbox.setToolTip(
            "Richiede pdflatex o tectonic installato. Corregge automaticamente errori."
        )
        layout.addWidget(self.create_pdf_checkbox)

        # ===== PROCESS BUTTON =====
        self.process_btn = QPushButton("Genera riassunto")
        self.process_btn.setFont(QFont("Inter", 15, QFont.Weight.DemiBold))
        self.process_btn.setFixedHeight(52)
        self.process_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.process_btn.clicked.connect(self._start_processing)
        layout.addWidget(self.process_btn)

        # ===== PROGRESS SECTION =====
        self.progress_bar = QProgressBar()
        self.progress_bar.setFormat("")
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet(f"color: {_TEXT_SECONDARY}; font-size: 13px;")
        self.progress_label.setFixedHeight(20)
        self.progress_label.hide()
        layout.addWidget(self.progress_label)

        # ===== LOG SECTION =====
        log_header_row = QHBoxLayout()
        log_header = QLabel("Log")
        log_header.setFont(QFont("Inter", 13, QFont.Weight.DemiBold))
        log_header.setFixedHeight(22)
        log_header_row.addWidget(log_header)
        log_header_row.addStretch()
        layout.addLayout(log_header_row)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(120)
        self.log_text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.log_text)

        # ===== BOTTOM BUTTONS =====
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(12)

        self.open_btn = QPushButton("Apri cartella")
        self.open_btn.setFixedHeight(44)
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open_folder)
        bottom.addWidget(self.open_btn)

        bottom.addStretch()

        overleaf_btn = QPushButton("Apri Overleaf")
        overleaf_btn.setFixedHeight(44)
        overleaf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        overleaf_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {_SUCCESS};
                color: white;
            }}
            QPushButton:hover {{
                background-color: {_SUCCESS_HOVER};
            }}
            QPushButton:pressed {{
                background-color: {_SUCCESS_PRESSED};
            }}
        """)
        overleaf_btn.clicked.connect(
            lambda: __import__("webbrowser").open("https://overleaf.com/project")
        )
        bottom.addWidget(overleaf_btn)

        layout.addLayout(bottom)


    def _log(self, msg: str):
        self.log_text.append(msg)
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _set_file(self, path: str):
        p = Path(path)
        if not p.exists():
            self._log(f"File non trovato: {path}")
            return

        if p.suffix.lower() != ".pdf":
            QMessageBox.warning(self, "Errore", "Solo file PDF sono supportati.")
            return

        self.input_file = p

        with fitz.open(p) as doc:
            pages = len(doc)

        self.file_label.setText(f"{p.name} — {pages} pagine")
        self.file_label.setStyleSheet(f"color: {_SUCCESS}; font-size: 13px;")
        self.drop_zone.set_file(p.name)
        self.clear_btn.show()
        self._log(f"Selezionato: {p.name} ({pages} pagine)")

    def _clear_file(self):
        self.input_file = None
        self.file_label.setText("Nessun file selezionato")
        self.file_label.setStyleSheet(f"color: {_TEXT_MUTED}; font-size: 13px;")
        self.drop_zone.reset()
        self.clear_btn.hide()

    def _select_output(self):
        d = QFileDialog.getExistingDirectory(self, "Seleziona cartella")
        if d:
            self.output_dir = Path(d)
            self.dest_entry.setText(str(self.output_dir))

    def _start_processing(self):
        if not self.input_file:
            QMessageBox.warning(self, "Attenzione", "Seleziona un file PDF.")
            return

        if not self.settings.gemini_api_key:
            QMessageBox.critical(
                self, "Errore",
                "API key mancante.\n\nCrea un file .env con:\nGEMINI_API_KEY=la_tua_chiave\n\n"
                "Oppure usa Impostazioni per configurare le chiavi."
            )
            return

        self.output_dir = Path(self.dest_entry.text())
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.process_btn.setEnabled(False)
        self.process_btn.setText("Elaborazione in corso...")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.progress_label.show()
        self.log_text.clear()

        self._log("Avvio pipeline LangChain...")
        self._log("Strategia: STUFF (documento completo, zero perdite)")
        self._log("Estrazione: PyMuPDF4LLM (PDF > Markdown)")
        if len(self.api_keys) > 1:
            self._log(f"API keys configurate: {len(self.api_keys)} (rotazione automatica)")
        self._log("")

        self.worker = ProcessingThread(
            self.input_file,
            self.output_dir,
            self.settings,
            api_keys=self.api_keys,
            create_pdf=self.create_pdf_checkbox.isChecked()
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_success)
        self.worker.finished_error.connect(self._on_error)
        self.worker.start()

    def _on_progress(self, msg: str, pct: int):
        if pct >= 0:
            self.progress_bar.setValue(pct)
        self.progress_label.setText(msg)
        self._log(msg)

    def _on_success(self, path: str, stats: dict):
        self.progress_bar.hide()
        self.progress_label.hide()
        self.process_btn.setEnabled(True)
        self.process_btn.setText("Genera riassunto")
        self.open_btn.setEnabled(True)

        sep = "-" * 50
        self._log(f"\n{sep}")
        self._log("ELABORAZIONE COMPLETATA")
        self._log(sep)
        self._log(f"\nOutput: {path}")
        self._log(f"\nStatistiche:")
        self._log(f"  Pagine elaborate:  {stats.get('total_pages', 'N/A')}")
        self._log(f"  Chunk processati:  {stats.get('total_chunks', 'N/A')}")
        self._log(f"  Chiamate API:      {stats.get('api_calls', 'N/A')}")
        self._log(f"  Tempo totale:      {stats.get('processing_time_seconds', 'N/A')}s")
        self._log(f"  Caratteri input:   {stats.get('total_characters_input', 0):,}")
        self._log(f"  Caratteri output:  {stats.get('total_characters_output', 0):,}")

        if stats.get('output_files'):
            self._log(f"\nFile generati:")
            for key, filepath in stats['output_files'].items():
                self._log(f"  {key}: {Path(filepath).name}")

        QMessageBox.information(
            self, "Completato",
            f"Riassunto generato con successo!\n\n"
            f"{path}\n\n"
            f"{stats.get('total_pages', 0)} pagine, "
            f"{stats.get('api_calls', 0)} chiamate API, "
            f"{stats.get('processing_time_seconds', 0)}s"
        )

    def _on_error(self, error: str):
        self.progress_bar.hide()
        self.progress_label.hide()
        self.process_btn.setEnabled(True)
        self.process_btn.setText("Genera riassunto")

        self._log(f"\nERRORE:\n{error}")
        QMessageBox.critical(self, "Errore", f"Elaborazione fallita:\n\n{error[:500]}")

    def _open_folder(self):
        if sys.platform == "darwin":
            subprocess.run(["open", str(self.output_dir)])
        elif sys.platform == "win32":
            subprocess.run(["explorer", str(self.output_dir)])
        else:
            subprocess.run(["xdg-open", str(self.output_dir)])

    def _open_settings(self):
        """Open the settings dialog."""
        dialog = SettingsDialog(self, self.settings, self.app_settings)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._log(f"API configurata — Modello: {self.settings.model_name}")


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
