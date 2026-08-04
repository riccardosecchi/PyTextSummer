"""PyQt desktop interface for PyTextSummer."""

from __future__ import annotations

import json
import logging
import multiprocessing
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from multiprocessing.connection import Connection
from pathlib import Path

import keyring
import pymupdf
from keyring.errors import KeyringError
from PyQt6.QtCore import QSettings, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QCloseEvent,
    QDesktopServices,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QIcon,
    QPalette,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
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

from summarizer import (
    DEFAULT_AGY_MODEL,
    DEFAULT_MODEL,
    PyTextSummerError,
    Settings,
    Summarizer,
    SummaryResult,
    compile_latex,
    find_agy,
    verify_api_key,
)

LOGGER = logging.getLogger(__name__)
ORGANIZATION = "PyTextSummer"
APPLICATION = "PyTextSummer"
KEYRING_SERVICE = "PyTextSummer"
KEYRING_ACCOUNT = "gemini-api-keys"
MAX_API_KEYS = 10
API_MODEL_OPTIONS = ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite")
AGY_MODEL_OPTIONS = (
    "gemini-3.6-flash-high",
    "gemini-3.6-flash-medium",
    "gemini-3.6-flash-low",
    "gemini-3.1-pro-high",
    "gemini-3.1-pro-low",
)
AGY_INSTALL_URL = "https://antigravity.google/cli/install.sh"
AGY_INSTALL_URL_WINDOWS = "https://antigravity.google/cli/install.ps1"


def build_style_sheet(dark: bool) -> str:
    """Return the small semantic layer that sits on top of the native Qt palette."""

    colors = (
        {
            "muted": "#b7c0ca",
            "disabled_text": "#8c959f",
            "control_border": "#6e7681",
            "success": "#56d364",
            "error": "#ff7b72",
            "warning": "#e3b341",
            "accent": "#1f6feb",
            "accent_hover": "#1158c7",
            "focus": "#79c0ff",
            "danger_border": "#b65757",
            "danger_hover": "#3c1e22",
            "drop_active": "#172235",
            "drop_selected": "#14251b",
            "selected_border": "#3fb950",
            "notice_background": "#14253d",
        }
        if dark
        else {
            "muted": "#57606a",
            "disabled_text": "#656d76",
            "control_border": "#8c959f",
            "success": "#1a7f37",
            "error": "#cf222e",
            "warning": "#7d4e00",
            "accent": "#0969da",
            "accent_hover": "#0550ae",
            "focus": "#0969da",
            "danger_border": "#cf222e",
            "danger_hover": "#ffebe9",
            "drop_active": "#ddf4ff",
            "drop_selected": "#dafbe1",
            "selected_border": "#1a7f37",
            "notice_background": "#ddf4ff",
        }
    )
    return f"""
QWidget {{ color: palette(window-text); }}
QMainWindow, QDialog {{ background: palette(window); }}
QScrollArea {{ background: transparent; border: 0; }}
QLabel[muted="true"] {{ color: {colors["muted"]}; }}
QLabel[tone="success"] {{ color: {colors["success"]}; }}
QLabel[tone="error"] {{ color: {colors["error"]}; }}
QLabel[tone="warning"] {{ color: {colors["warning"]}; }}
QLabel[notice="true"] {{
    background: {colors["notice_background"]};
    border: 1px solid {colors["focus"]};
    border-radius: 7px;
    padding: 10px 12px;
}}
QLineEdit, QComboBox, QListWidget, QTextEdit {{
    background: palette(base);
    color: palette(text);
    border: 1px solid {colors["control_border"]};
    border-radius: 7px;
    padding: 9px 11px;
    selection-background-color: palette(highlight);
    selection-color: palette(highlighted-text);
}}
QLineEdit {{ placeholder-text-color: {colors["muted"]}; }}
QLineEdit:disabled, QComboBox:disabled, QListWidget:disabled, QTextEdit:disabled,
QCheckBox:disabled, QLabel:disabled {{ color: {colors["disabled_text"]}; }}
QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTextEdit:focus {{
    border: 2px solid {colors["focus"]};
}}
QPushButton {{
    background: {colors["accent"]};
    border: 1px solid {colors["accent"]};
    border-radius: 7px;
    color: white;
    min-height: 40px;
    padding: 0 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {colors["accent_hover"]};
    border-color: {colors["accent_hover"]};
}}
QPushButton:focus {{ border: 2px solid {colors["focus"]}; }}
QPushButton:disabled {{
    background: palette(button);
    border-color: {colors["control_border"]};
    color: {colors["disabled_text"]};
}}
QPushButton[role="secondary"] {{
    background: palette(button);
    border-color: {colors["control_border"]};
    color: palette(button-text);
}}
QPushButton[role="secondary"]:hover {{ border-color: {colors["focus"]}; }}
QPushButton[role="secondary"]:disabled {{
    background: palette(button);
    border-color: {colors["control_border"]};
    color: {colors["disabled_text"]};
}}
QPushButton[role="danger"] {{
    background: transparent;
    border-color: {colors["danger_border"]};
    color: {colors["error"]};
}}
QPushButton[role="danger"]:hover {{
    background: {colors["danger_hover"]}; border-color: {colors["error"]};
}}
QPushButton[role="danger"]:disabled {{
    background: palette(button);
    border-color: {colors["control_border"]};
    color: {colors["disabled_text"]};
}}
QPushButton#dropZone {{
    background: palette(base);
    color: palette(text);
    border: 2px dashed {colors["control_border"]};
    border-radius: 10px;
    min-height: 140px;
}}
QPushButton#dropZone:hover, QPushButton#dropZone:focus {{
    border-color: {colors["focus"]}; background: {colors["drop_active"]};
}}
QPushButton#dropZone[state="active"] {{
    border-style: solid; border-color: {colors["focus"]}; background: {colors["drop_active"]};
}}
QPushButton#dropZone[state="selected"] {{
    border-style: solid;
    border-color: {colors["selected_border"]};
    background: {colors["drop_selected"]};
}}
QProgressBar {{
    background: palette(button);
    border: 1px solid {colors["control_border"]};
    border-radius: 6px;
    min-height: 20px;
    max-height: 20px;
    text-align: center;
}}
QProgressBar::chunk {{ background: {colors["accent"]}; border-radius: 5px; }}
QCheckBox {{ spacing: 9px; }}
"""


def apply_style_sheet(app: QApplication, scheme: Qt.ColorScheme | None = None) -> None:
    if scheme is None:
        scheme = app.styleHints().colorScheme()
    dark = (
        app.palette().color(QPalette.ColorRole.Window).lightness() < 128
        if scheme == Qt.ColorScheme.Unknown
        else scheme == Qt.ColorScheme.Dark
    )
    app.setStyleSheet(build_style_sheet(dark))


def _set_heading_font(widget: QWidget, point_delta: float) -> None:
    font = widget.font()
    font.setPointSizeF(max(10.0, font.pointSizeF() + point_delta))
    font.setBold(True)
    widget.setFont(font)


def _asset_path(name: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / "assets" / name


def _set_property(widget: QWidget, name: str, value: str) -> None:
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _write_agy_login_script(marker: Path, model: str) -> Path:
    if sys.platform == "win32":
        script = tempfile.NamedTemporaryFile(  # noqa: SIM115
            mode="w", encoding="utf-8", suffix=".ps1", delete=False
        )
        marker_value = str(marker).replace("'", "''")
        model_value = model.replace("'", "''")
        script.write(
            f"""$ErrorActionPreference = 'Stop'
$agy = Get-Command agy -ErrorAction SilentlyContinue
if (-not $agy) {{
    Write-Host 'Installazione di Antigravity CLI...'
    Invoke-Expression (Invoke-RestMethod '{AGY_INSTALL_URL_WINDOWS}')
    $agyPath = Join-Path $env:LOCALAPPDATA 'agy\\bin\\agy.exe'
}} else {{
    $agyPath = $agy.Source
}}
$models = & $agyPath models
$models | Write-Host
if ($LASTEXITCODE -eq 0 -and $models -contains '{model_value}') {{
    New-Item -ItemType File -Path '{marker_value}' -Force | Out-Null
    Write-Host 'Accesso completato. Puoi chiudere questa finestra.' -ForegroundColor Green
}} else {{
    Write-Host 'Accesso non completato. Riprova dalle Impostazioni.' -ForegroundColor Red
}}
Read-Host 'Premi Invio per chiudere'
Remove-Item -LiteralPath $PSCommandPath -Force
"""
        )
    else:
        script = tempfile.NamedTemporaryFile(  # noqa: SIM115
            mode="w", encoding="utf-8", suffix=".sh", delete=False
        )
        script.write(
            f"""#!/bin/bash
set -o pipefail
AGY="$(command -v agy 2>/dev/null || true)"
if [ -z "$AGY" ] && [ ! -x "$HOME/.local/bin/agy" ]; then
    echo 'Installazione di Antigravity CLI...'
    if ! curl -fsSL {shlex.quote(AGY_INSTALL_URL)} | bash; then
        echo 'Installazione non riuscita.'
        read -r -p 'Premi Invio per chiudere...'
        rm -f -- "$0"
        exit 1
    fi
fi
AGY="$(command -v agy 2>/dev/null || true)"
[ -n "$AGY" ] || AGY="$HOME/.local/bin/agy"
if MODELS="$("$AGY" models)" && \
    printf '%s\n' "$MODELS" | grep -Fxq {shlex.quote(model)}; then
    printf '%s\n' "$MODELS"
    touch {shlex.quote(str(marker))}
    echo 'Accesso completato. Puoi chiudere questa finestra.'
else
    echo 'Accesso non completato. Riprova dalle Impostazioni.'
fi
read -r -p 'Premi Invio per chiudere...'
rm -f -- "$0"
"""
        )
    script.close()
    path = Path(script.name)
    if sys.platform != "win32":
        path.chmod(0o700)
    return path


def open_agy_login_terminal(model: str) -> Path:
    """Open the official AGY install/login flow in a separate terminal."""

    marker = Path(tempfile.gettempdir()) / f"pytextsummer-agy-{uuid.uuid4().hex}.ok"
    script = _write_agy_login_script(marker, model)
    if sys.platform == "darwin":
        command = shlex.quote(str(script))
        apple_string = '"' + command.replace("\\", "\\\\").replace('"', '\\"') + '"'
        subprocess.Popen(  # noqa: S603
            [
                "/usr/bin/osascript",
                "-e",
                'tell application "Terminal" to activate',
                "-e",
                f'tell application "Terminal" to do script {apple_string}',
            ]
        )
    elif sys.platform == "win32":
        powershell = shutil.which("powershell.exe") or "powershell.exe"
        subprocess.Popen(  # noqa: S603
            [
                powershell,
                "-NoLogo",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
    else:
        terminals = (
            ("x-terminal-emulator", ["-e", "bash", str(script)]),
            ("gnome-terminal", ["--", "bash", str(script)]),
            ("konsole", ["-e", "bash", str(script)]),
            ("xterm", ["-e", "bash", str(script)]),
        )
        for executable, arguments in terminals:
            if shutil.which(executable):
                subprocess.Popen([executable, *arguments])  # noqa: S603
                break
        else:
            script.unlink(missing_ok=True)
            raise PyTextSummerError("Nessun terminale grafico disponibile per il login.")
    return marker


def load_api_keys() -> tuple[str, ...]:
    try:
        payload = keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
    except KeyringError as error:
        raise PyTextSummerError(
            f"Impossibile leggere le API key dal portachiavi: {error}"
        ) from error
    if not payload:
        return ()
    try:
        keys = json.loads(payload)
    except json.JSONDecodeError as error:
        raise PyTextSummerError("Le API key salvate non sono leggibili. Reimpostale.") from error
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
        raise PyTextSummerError("Le API key salvate non sono valide. Reimpostale.")
    return tuple(key for key in keys if key.strip())


def save_api_keys(api_keys: tuple[str, ...]) -> None:
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, json.dumps(api_keys))
    except KeyringError as error:
        raise PyTextSummerError(
            f"Impossibile salvare le API key nel portachiavi: {error}"
        ) from error


def _process_document(
    connection: Connection,
    input_file: Path,
    output_dir: Path,
    settings: Settings,
    create_pdf: bool,
) -> None:
    """Run one document job in a process that the GUI can safely terminate."""

    try:
        result = Summarizer(
            settings, lambda message, percent: connection.send(("progress", message, percent))
        ).process(input_file, output_dir)
        pdf_path: Path | None = None
        if create_pdf:
            connection.send(("progress", "Compilazione del PDF…", 95))
            pdf_path = compile_latex(result.tex_path)
        connection.send(("succeeded", result, pdf_path))
    except PyTextSummerError as error:
        connection.send(("failed", str(error)))
    except Exception:
        LOGGER.exception("Unexpected processing failure")
        connection.send(
            ("failed", "Errore inatteso. Controlla il log dell'applicazione e riprova.")
        )
    finally:
        connection.close()


def _verify_api_keys(connection: Connection, api_keys: tuple[str, ...], model: str) -> None:
    try:
        all_valid = True
        for index, api_key in enumerate(api_keys):
            try:
                verify_api_key(api_key, model)
                connection.send(("checked", index, True, "Valida"))
            except PyTextSummerError as error:
                all_valid = False
                connection.send(("checked", index, False, str(error)))
        connection.send(("completed", all_valid))
    except Exception:
        LOGGER.exception("Unexpected API key verification failure")
        connection.send(("failed", "La verifica si è interrotta. Riprova."))
    finally:
        connection.close()


class DropZone(QPushButton):
    file_selected = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._selected = False
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Seleziona un file PDF")
        self.setAccessibleDescription(
            "Apre la finestra di selezione; accetta anche un singolo PDF trascinato."
        )
        self.setMinimumHeight(140)
        self.setMaximumHeight(160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.clicked.connect(self.choose_file)
        _set_property(self, "state", "idle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title = QLabel("Scegli un PDF")
        _set_heading_font(self.title, 2)
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        self.detail = QLabel("Trascinalo qui oppure premi Invio per sfogliare")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        self.detail.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        _set_property(self.detail, "muted", "true")
        layout.addWidget(self.detail)

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Seleziona PDF", "", "PDF (*.pdf)")
        if path:
            self.file_selected.emit(path)

    def set_selected(self, name: str, pages: int) -> None:
        self._selected = True
        self.title.setText(name)
        self.detail.setText(f"{pages:,} pagine · premi Invio per sostituire il file")
        _set_property(self, "state", "selected")

    def reset(self) -> None:
        self._selected = False
        self.title.setText("Scegli un PDF")
        self.detail.setText("Trascinalo qui oppure premi Invio per sfogliare")
        _set_property(self, "state", "idle")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].toLocalFile().lower().endswith(".pdf"):
            event.acceptProposedAction()
            _set_property(self, "state", "active")

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        _set_property(self, "state", "selected" if self._selected else "idle")
        event.accept()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        if urls:
            self.file_selected.emit(urls[0].toLocalFile())
            event.acceptProposedAction()


class SettingsDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        api_keys: tuple[str, ...],
        backend: str,
        api_model: str,
        agy_model: str,
        app_settings: QSettings,
    ) -> None:
        super().__init__(parent)
        self.api_keys = api_keys
        self.app_settings = app_settings
        self.verification_process: multiprocessing.Process | None = None
        self.verification_pipe: Connection | None = None
        self.verification_timer = QTimer(self)
        self.verification_timer.timeout.connect(self._poll_key_verification)
        self.agy_auth_marker: Path | None = None
        self.agy_auth_timer = QTimer(self)
        self.agy_auth_timer.timeout.connect(self._check_agy_login)
        self.setWindowTitle("Impostazioni Gemini")
        self.setMinimumSize(480, 480)
        self.resize(560, 660)
        self.setSizeGripEnabled(True)
        self.setModal(True)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(20, 20, 20, 20)
        outer_layout.setSpacing(14)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer_layout.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(14)

        title = QLabel("Connessione a Gemini")
        _set_heading_font(title, 4)
        layout.addWidget(title)

        description = QLabel(
            "Le chiavi vengono salvate nel portachiavi protetto del sistema. "
            "Se una quota termina, l'app prova automaticamente la chiave successiva."
        )
        description.setWordWrap(True)
        _set_property(description, "muted", "true")
        layout.addWidget(description)

        self.agy_backend = QCheckBox("Usa Antigravity CLI con accesso Google")
        self.agy_backend.setChecked(backend == "agy")
        self.agy_backend.setToolTip(
            "Usa la quota dell'account Google tramite il CLI ufficiale Antigravity."
        )
        self.agy_backend.toggled.connect(self._update_backend_ui)
        layout.addWidget(self.agy_backend)

        self.agy_login_button = QPushButton(
            "Accedi con Google" if find_agy() else "Installa e accedi con Google"
        )
        self.agy_login_button.setProperty("role", "secondary")
        self.agy_login_button.clicked.connect(self._start_agy_login)
        layout.addWidget(self.agy_login_button)

        layout.addWidget(QLabel("API key"))
        self.key_list = QListWidget()
        self.key_list.setAccessibleName("API key configurate")
        self.key_list.setAccessibleDescription(
            "Elenco delle chiavi salvate; i valori sono mascherati."
        )
        self.key_list.setMinimumHeight(150)
        self.key_list.currentRowChanged.connect(self._update_remove_button)
        layout.addWidget(self.key_list)
        for api_key in api_keys:
            self._append_key(api_key)

        add_row = QHBoxLayout()
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Incolla una nuova API key")
        self.key_input.setAccessibleName("Nuova API key")
        self.key_input.returnPressed.connect(self._add_key)
        add_row.addWidget(self.key_input)

        self.add_button = QPushButton("Aggiungi")
        self.add_button.setProperty("role", "secondary")
        self.add_button.clicked.connect(self._add_key)
        add_row.addWidget(self.add_button)
        layout.addLayout(add_row)

        self.remove_button = QPushButton("Rimuovi la chiave selezionata")
        self.remove_button.setProperty("role", "danger")
        self.remove_button.clicked.connect(self._remove_key)
        self.remove_button.setEnabled(False)
        layout.addWidget(self.remove_button)

        layout.addWidget(QLabel("Modello"))
        self.api_model_input = QComboBox()
        self.api_model_input.setEditable(True)
        self.api_model_input.addItems(API_MODEL_OPTIONS)
        self.api_model_input.setCurrentText(api_model)
        self.api_model_input.setAccessibleName("Modello Gemini API")
        layout.addWidget(self.api_model_input)

        self.agy_model_input = QComboBox()
        self.agy_model_input.setEditable(True)
        self.agy_model_input.addItems(AGY_MODEL_OPTIONS)
        self.agy_model_input.setCurrentText(agy_model)
        self.agy_model_input.setAccessibleName("Modello Antigravity")
        layout.addWidget(self.agy_model_input)

        self.status = QLabel("Verifica tutte le chiavi prima di salvarle.")
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Stato verifica credenziali")
        _set_property(self.status, "muted", "true")
        layout.addWidget(self.status)
        layout.addStretch()

        button_row = QHBoxLayout()
        self.cancel_button = QPushButton("Annulla")
        self.cancel_button.setProperty("role", "secondary")
        self.cancel_button.clicked.connect(self._cancel_or_reject)
        button_row.addWidget(self.cancel_button)
        button_row.addStretch()

        self.save_button = QPushButton("Verifica e salva")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._verify_and_save)
        button_row.addWidget(self.save_button)
        outer_layout.addLayout(button_row)
        self._update_backend_ui(self.agy_backend.isChecked())

    def _append_key(self, api_key: str) -> None:
        item = QListWidgetItem(self._masked_label(api_key))
        item.setData(Qt.ItemDataRole.UserRole, api_key)
        self.key_list.addItem(item)

    def _masked_label(self, api_key: str, status: str = "") -> str:
        suffix = api_key[-4:] if len(api_key) >= 4 else "••••"
        label = f"Chiave ••••{suffix}"
        return f"{label} — {status}" if status else label

    def _keys(self) -> tuple[str, ...]:
        return tuple(
            self.key_list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.key_list.count())
        )

    def _add_key(self) -> None:
        api_key = self.key_input.text().strip()
        if not api_key:
            self._show_status("Inserisci una API key.", "error")
            return
        if self.key_list.count() >= MAX_API_KEYS:
            self._show_status(f"Puoi salvare al massimo {MAX_API_KEYS} chiavi.", "error")
            return
        if api_key in self._keys():
            self._show_status("Questa API key è già presente.", "warning")
            return
        self._append_key(api_key)
        self.key_input.clear()
        self._show_status("Chiave aggiunta. Verifica prima di salvare.", "warning")

    def _remove_key(self) -> None:
        row = self.key_list.currentRow()
        if row < 0:
            self._show_status("Seleziona la chiave da rimuovere.", "warning")
            return
        self.key_list.takeItem(row)
        self._show_status("Chiave rimossa. Verifica prima di salvare.", "warning")

    def _update_remove_button(self, _row: int = -1) -> None:
        self.remove_button.setEnabled(
            not self.agy_backend.isChecked()
            and self.verification_process is None
            and self.key_list.currentRow() >= 0
        )

    def _update_backend_ui(self, use_agy: bool) -> None:
        for widget in (self.key_list, self.key_input, self.add_button):
            widget.setEnabled(not use_agy)
        self._update_remove_button()
        self.api_model_input.setVisible(not use_agy)
        self.agy_model_input.setVisible(use_agy)
        self.agy_login_button.setVisible(use_agy)
        self.save_button.setText("Salva" if use_agy else "Verifica e salva")
        if use_agy:
            self._show_status(
                "Accedi con Google nel terminale, poi salva le impostazioni.", "warning"
            )
        else:
            self._show_status("Verifica tutte le chiavi prima di salvarle.", "warning")

    def _start_agy_login(self) -> None:
        model = self.agy_model_input.currentText().strip()
        if not model:
            self._show_status("Seleziona un modello Antigravity.", "error")
            return
        try:
            self.agy_auth_marker = open_agy_login_terminal(model)
        except (OSError, PyTextSummerError) as error:
            self._show_status(f"Impossibile aprire il terminale: {error}", "error")
            return
        self.agy_auth_timer.start(500)
        self._show_status("Completa l'accesso Google nel terminale aperto.", "warning")

    def _check_agy_login(self) -> None:
        if not self.agy_auth_marker or not self.agy_auth_marker.exists():
            return
        self.agy_auth_marker.unlink(missing_ok=True)
        self.agy_auth_timer.stop()
        self.agy_login_button.setText("Accedi di nuovo con Google")
        self._show_status("Accesso Google completato. Puoi salvare.", "success")

    def _verify_and_save(self) -> None:
        if self.agy_backend.isChecked():
            model = self.agy_model_input.currentText().strip()
            if not model:
                self._show_status("Seleziona un modello Antigravity.", "error")
                return
            self.app_settings.setValue("backend", "agy")
            self.app_settings.setValue("agy_model", model)
            self.accept()
            return

        api_keys = self._keys()
        model = self.api_model_input.currentText().strip()
        if not api_keys:
            self._show_status("Aggiungi almeno una API key.", "error")
            return
        if not model:
            self._show_status("Inserisci il nome del modello Gemini.", "error")
            return

        self._show_status(f"Verifica di {len(api_keys)} chiavi in corso…", "warning")
        receive_pipe, send_pipe = multiprocessing.get_context("spawn").Pipe(duplex=False)
        self.verification_pipe = receive_pipe
        self.verification_process = multiprocessing.get_context("spawn").Process(
            target=_verify_api_keys,
            args=(send_pipe, api_keys, model),
            daemon=True,
        )
        self._set_verification_busy(True)
        try:
            self.verification_process.start()
        except OSError as error:
            send_pipe.close()
            self._cleanup_verification()
            self._set_verification_busy(False)
            self._show_status(f"Impossibile avviare la verifica: {error}", "error")
            return
        send_pipe.close()
        self.verification_timer.start(50)

    def _poll_key_verification(self) -> None:
        pipe = self.verification_pipe
        process = self.verification_process
        if not pipe or not process:
            return
        handled_terminal_message = False
        try:
            while pipe.poll():
                message = pipe.recv()
                if message[0] == "checked":
                    self._on_key_checked(*message[1:])
                elif message[0] == "completed":
                    handled_terminal_message = True
                    self._cleanup_verification()
                    self._on_verification_complete(message[1])
                    break
                elif message[0] == "failed":
                    handled_terminal_message = True
                    self._cleanup_verification()
                    self._set_verification_busy(False)
                    self._show_status(message[1], "error")
                    break
        except (EOFError, OSError):
            pass
        if not handled_terminal_message and self.verification_process and not process.is_alive():
            exit_code = process.exitcode
            self._cleanup_verification()
            self._set_verification_busy(False)
            self._show_status(
                f"La verifica si è interrotta (codice {exit_code}). Riprova.", "error"
            )

    def _set_verification_busy(self, busy: bool) -> None:
        use_agy = self.agy_backend.isChecked()
        for widget in (
            self.agy_backend,
            self.key_list,
            self.key_input,
            self.add_button,
            self.api_model_input,
            self.agy_model_input,
            self.agy_login_button,
            self.save_button,
        ):
            widget.setEnabled(not busy)
        if not busy:
            self._update_backend_ui(use_agy)
        self.cancel_button.setText("Interrompi verifica" if busy else "Annulla")
        self._update_remove_button()

    def _cleanup_verification(self) -> None:
        self.verification_timer.stop()
        process = self.verification_process
        pipe = self.verification_pipe
        self.verification_process = None
        self.verification_pipe = None
        if process and process.pid is not None:
            process.join(timeout=1)
        if pipe:
            pipe.close()

    def _cancel_verification(self) -> None:
        process = self.verification_process
        if not process:
            return
        self.verification_timer.stop()
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        if process.is_alive():
            process.kill()
        self._cleanup_verification()
        self._set_verification_busy(False)
        self._show_status("Verifica interrotta. Le chiavi non sono state salvate.", "warning")

    def _on_key_checked(self, index: int, valid: bool, message: str) -> None:
        item = self.key_list.item(index)
        api_key = item.data(Qt.ItemDataRole.UserRole)
        item.setText(self._masked_label(api_key, "Valida" if valid else message))

    def _on_verification_complete(self, all_valid: bool) -> None:
        self._set_verification_busy(False)
        if not all_valid:
            self._show_status(
                "Una o più chiavi non funzionano. Rimuovile o controlla modello e autorizzazioni.",
                "error",
            )
            return

        self.api_keys = self._keys()
        try:
            save_api_keys(self.api_keys)
        except PyTextSummerError as error:
            self._show_status(str(error), "error")
            return
        self.app_settings.setValue("backend", "api")
        self.app_settings.setValue("model", self.api_model_input.currentText().strip())
        self.accept()

    def _show_status(self, message: str, tone: str) -> None:
        self.status.setText(message)
        self.status.setAccessibleDescription(message)
        _set_property(self.status, "tone", tone)

    def _cancel_or_reject(self) -> None:
        if self.verification_process:
            self._cancel_verification()
            return
        self.reject()

    def reject(self) -> None:
        if self.verification_process:
            self._cancel_verification()
        self.agy_auth_timer.stop()
        super().reject()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.app_settings = QSettings(ORGANIZATION, APPLICATION)
        self.input_file: Path | None = None
        self.result_path: Path | None = None
        self.worker_process: multiprocessing.Process | None = None
        self.worker_pipe: Connection | None = None
        self.worker_timer = QTimer(self)
        self.worker_timer.timeout.connect(self._poll_worker)
        self.backend = self.app_settings.value("backend", "api", str)
        self.api_model = self.app_settings.value("model", DEFAULT_MODEL, str)
        self.agy_model = self.app_settings.value("agy_model", DEFAULT_AGY_MODEL, str)
        default_output = Path.home() / "Documents" / "PyTextSummer"
        self.output_dir = Path(self.app_settings.value("output_dir", str(default_output), str))
        self.startup_error = ""
        try:
            self.api_keys = load_api_keys()
        except PyTextSummerError as error:
            self.api_keys = ()
            self.startup_error = str(error)

        self.setWindowTitle("PyTextSummer")
        self.setMinimumSize(640, 560)
        self.resize(900, 780)
        self._setup_ui()
        if self.startup_error:
            self._log(self.startup_error)

    def _setup_ui(self) -> None:
        scroll = QScrollArea()
        self.scroll_area = scroll
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.setCentralWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(36, 28, 36, 28)
        layout.setSpacing(18)

        header = QHBoxLayout()
        icon_path = _asset_path("pytextsummer-icon.png")
        if icon_path.exists():
            icon_label = QLabel()
            icon_label.setPixmap(QIcon(str(icon_path)).pixmap(42, 42))
            icon_label.setAccessibleName("Logo PyTextSummer")
            header.addWidget(icon_label, alignment=Qt.AlignmentFlag.AlignTop)
        heading_group = QVBoxLayout()
        heading_group.setSpacing(3)
        title = QLabel("PyTextSummer")
        _set_heading_font(title, 8)
        heading_group.addWidget(title)
        subtitle = QLabel("Dal PDF a un riassunto LaTeX strutturato, in un solo passaggio")
        subtitle.setWordWrap(True)
        _set_property(subtitle, "muted", "true")
        heading_group.addWidget(subtitle)
        header.addLayout(heading_group)
        header.addStretch()

        self.settings_button = QPushButton("Impostazioni")
        self.settings_button.setProperty("role", "secondary")
        self.settings_button.clicked.connect(self._open_settings)
        header.addWidget(self.settings_button, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.drop_zone = DropZone()
        self.drop_zone.file_selected.connect(self._set_file)
        layout.addWidget(self.drop_zone)

        output_label = QLabel("Cartella di output")
        _set_heading_font(output_label, 0)
        layout.addWidget(output_label)

        output_row = QHBoxLayout()
        self.output_input = QLineEdit(str(self.output_dir))
        self.output_input.setAccessibleName("Cartella di output")
        output_row.addWidget(self.output_input)
        self.browse_button = QPushButton("Sfoglia")
        self.browse_button.setProperty("role", "secondary")
        self.browse_button.clicked.connect(self._select_output)
        output_row.addWidget(self.browse_button)
        layout.addLayout(output_row)

        self.create_pdf = QCheckBox("Compila anche il PDF con Tectonic o pdfLaTeX")
        self.create_pdf.setToolTip(
            "Il file .tex viene sempre conservato, anche se la compilazione fallisce."
        )
        layout.addWidget(self.create_pdf)

        self.privacy_note = QLabel(
            "Il testo estratto dal PDF verrà inviato al servizio Google selezionato. "
            "Il file originale resta invariato."
        )
        self.privacy_note.setWordWrap(True)
        self.privacy_note.setAccessibleName("Informativa sul trattamento del PDF")
        _set_property(self.privacy_note, "notice", "true")
        layout.addWidget(self.privacy_note)

        process_row = QHBoxLayout()
        self.process_button = QPushButton("Genera il riassunto")
        self.process_button.setMinimumHeight(48)
        self.process_button.setEnabled(False)
        self.process_button.clicked.connect(self._start_processing)
        process_row.addWidget(self.process_button, stretch=1)
        self.cancel_process_button = QPushButton("Interrompi")
        self.cancel_process_button.setProperty("role", "danger")
        self.cancel_process_button.setMinimumHeight(48)
        self.cancel_process_button.setAccessibleDescription(
            "Interrompe subito l'elaborazione in corso."
        )
        self.cancel_process_button.clicked.connect(self._cancel_processing)
        self.cancel_process_button.hide()
        process_row.addWidget(self.cancel_process_button)
        layout.addLayout(process_row)

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setFormat("%p%")
        self.progress.setAccessibleName("Avanzamento elaborazione")
        self.progress.hide()
        layout.addWidget(self.progress)

        self.status = QLabel("Seleziona un PDF per iniziare.")
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Stato elaborazione")
        _set_property(self.status, "muted", "true")
        layout.addWidget(self.status)

        activity_label = QLabel("Attività")
        _set_heading_font(activity_label, 0)
        layout.addWidget(activity_label)
        self.activity_hint = QLabel(
            "Qui vedrai estrazione, generazione e salvataggio dopo aver scelto un PDF."
        )
        self.activity_hint.setWordWrap(True)
        _set_property(self.activity_hint, "muted", "true")
        layout.addWidget(self.activity_hint)

        self.log = QTextEdit()
        self.log.setObjectName("activityLog")
        self.log.setReadOnly(True)
        self.log.setAccessibleName("Registro elaborazione")
        self.log.setMinimumHeight(120)
        self.log.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.log.hide()
        layout.addWidget(self.log)

        footer = QHBoxLayout()
        self.open_result_button = QPushButton("Apri il risultato")
        self.open_result_button.setProperty("role", "secondary")
        self.open_result_button.setEnabled(False)
        self.open_result_button.clicked.connect(self._open_result)
        footer.addWidget(self.open_result_button)
        footer.addStretch()
        self.open_folder_button = QPushButton("Apri la cartella")
        self.open_folder_button.setProperty("role", "secondary")
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.clicked.connect(self._open_folder)
        footer.addWidget(self.open_folder_button)
        layout.addLayout(footer)

    def _set_file(self, path: str) -> None:
        pdf_path = Path(path).expanduser()
        if not pdf_path.is_file() or pdf_path.suffix.lower() != ".pdf":
            QMessageBox.warning(self, "PDF non valido", "Seleziona un file PDF esistente.")
            return
        try:
            with pymupdf.open(pdf_path) as document:
                pages = len(document)
        except (OSError, RuntimeError, ValueError) as error:
            QMessageBox.warning(self, "PDF illeggibile", str(error))
            return

        self.input_file = pdf_path.resolve()
        self.process_button.setEnabled(True)
        self.drop_zone.set_selected(pdf_path.name, pages)
        self.status.setText("Pronto. Controlla la cartella di output e avvia la generazione.")
        _set_property(self.status, "tone", "success")
        self._log(f"Selezionato {pdf_path.name} ({pages:,} pagine).")
        QTimer.singleShot(0, lambda: self.scroll_area.verticalScrollBar().setValue(0))

    def _select_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Scegli la cartella di output")
        if path:
            self.output_input.setText(path)

    def _start_processing(self) -> None:
        if not self.input_file:
            QMessageBox.information(self, "PDF richiesto", "Seleziona il PDF da riassumere.")
            self.drop_zone.setFocus()
            return
        if self.backend == "api" and not self.api_keys:
            QMessageBox.information(
                self,
                "Configura Gemini",
                "Aggiungi e verifica almeno una API key nelle Impostazioni.",
            )
            self._open_settings()
            return
        if self.backend == "agy" and not find_agy():
            QMessageBox.information(
                self,
                "Configura Antigravity",
                "Installa Antigravity CLI e accedi con Google dalle Impostazioni.",
            )
            self._open_settings()
            return

        output_text = self.output_input.text().strip()
        if not output_text:
            QMessageBox.warning(self, "Cartella richiesta", "Scegli una cartella di output.")
            self.output_input.setFocus()
            return
        self.output_dir = Path(output_text).expanduser()
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            QMessageBox.warning(
                self,
                "Cartella non disponibile",
                f"Non posso creare la cartella di output:\n{error}",
            )
            return

        self.app_settings.setValue("output_dir", str(self.output_dir))
        self.result_path = None
        self.open_result_button.setEnabled(False)
        self.open_folder_button.setEnabled(False)
        self.log.clear()
        self._set_busy(True)
        model = self.agy_model if self.backend == "agy" else self.api_model
        self._log(f"Backend: {'Antigravity CLI' if self.backend == 'agy' else 'Gemini API'}")
        self._log(f"Modello: {model}")
        self._log("Il testo estratto verrà inviato a Google per la generazione del riassunto.")

        settings = Settings(api_keys=self.api_keys, model=model, backend=self.backend)
        receive_pipe, send_pipe = multiprocessing.get_context("spawn").Pipe(duplex=False)
        self.worker_pipe = receive_pipe
        self.worker_process = multiprocessing.get_context("spawn").Process(
            target=_process_document,
            args=(
                send_pipe,
                self.input_file,
                self.output_dir,
                settings,
                self.create_pdf.isChecked(),
            ),
            daemon=True,
        )
        try:
            self.worker_process.start()
        except OSError as error:
            send_pipe.close()
            self._cleanup_worker()
            self._on_failure(f"Impossibile avviare l'elaborazione: {error}")
            return
        send_pipe.close()
        self.worker_timer.start(50)

    def _poll_worker(self) -> None:
        pipe = self.worker_pipe
        process = self.worker_process
        if not pipe or not process:
            return
        handled_terminal_message = False
        try:
            while pipe.poll():
                message = pipe.recv()
                if message[0] == "progress":
                    self._on_progress(*message[1:])
                elif message[0] == "succeeded":
                    handled_terminal_message = True
                    self._cleanup_worker()
                    self._on_success(*message[1:])
                    break
                elif message[0] == "failed":
                    handled_terminal_message = True
                    self._cleanup_worker()
                    self._on_failure(message[1])
                    break
        except (EOFError, OSError):
            pass
        if not handled_terminal_message and self.worker_process and not process.is_alive():
            exit_code = process.exitcode
            self._cleanup_worker()
            self._on_failure(f"L'elaborazione si è interrotta (codice {exit_code}). Riprova.")

    def _cleanup_worker(self) -> None:
        self.worker_timer.stop()
        process = self.worker_process
        pipe = self.worker_pipe
        self.worker_process = None
        self.worker_pipe = None
        if process and process.pid is not None:
            process.join(timeout=1)
        if pipe:
            pipe.close()

    def _cancel_processing(self) -> None:
        process = self.worker_process
        if not process:
            return
        self.worker_timer.stop()
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        if process.is_alive():
            process.kill()
        self._cleanup_worker()
        self._set_busy(False)
        message = "Elaborazione interrotta. Il PDF originale non è stato modificato."
        self.status.setText(message)
        self.status.setAccessibleDescription(message)
        _set_property(self.status, "tone", "warning")
        self._log(message)
        QApplication.alert(self, 0)

    def _set_busy(self, busy: bool) -> None:
        self.process_button.setEnabled(not busy)
        self.settings_button.setEnabled(not busy)
        self.drop_zone.setEnabled(not busy)
        self.output_input.setEnabled(not busy)
        self.browse_button.setEnabled(not busy)
        self.create_pdf.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.cancel_process_button.setVisible(busy)
        if busy:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.process_button.setText("Generazione in corso…")
            self.cancel_process_button.setFocus()
        else:
            self.process_button.setText("Genera il riassunto")
            self.process_button.setEnabled(self.input_file is not None)

    def _on_progress(self, message: str, percent: int) -> None:
        self.progress.setValue(max(0, percent))
        self.status.setText(message)
        self.status.setAccessibleDescription(message)
        self.progress.setAccessibleDescription(message)
        _set_property(self.status, "tone", "warning")
        self._log(message)

    def _on_success(self, result: SummaryResult, pdf_path: Path | None) -> None:
        self._set_busy(False)
        self.result_path = pdf_path or result.tex_path
        self.open_result_button.setEnabled(True)
        self.open_folder_button.setEnabled(True)
        self.status.setText("Riassunto completato e salvato.")
        self.status.setAccessibleDescription("Riassunto completato e salvato.")
        _set_property(self.status, "tone", "success")
        usage = "quota Antigravity" if self.backend == "agy" else f"{result.input_tokens:,} token"
        self._log(
            f"Completato: {result.pages:,} pagine, {usage}, {result.elapsed_seconds:.1f} secondi."
        )
        self._log(f"Risultato: {self.result_path}")
        QApplication.alert(self, 0)
        QMessageBox.information(
            self,
            "Riassunto completato",
            f"Il risultato è stato salvato in:\n{self.result_path}",
        )

    def _on_failure(self, message: str) -> None:
        self._set_busy(False)
        self.status.setText(message)
        self.status.setAccessibleDescription(message)
        _set_property(self.status, "tone", "error")
        self._log(f"Errore: {message}")
        QApplication.alert(self, 0)
        QMessageBox.critical(
            self,
            "Elaborazione non completata",
            f"{message}\n\nIl PDF originale non è stato modificato. "
            "Puoi correggere il problema e riprovare.",
        )

    def _open_settings(self) -> None:
        dialog = SettingsDialog(
            self,
            self.api_keys,
            self.backend,
            self.api_model,
            self.agy_model,
            self.app_settings,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.api_keys = dialog.api_keys
            self.backend = self.app_settings.value("backend", "api", str)
            self.api_model = self.app_settings.value("model", DEFAULT_MODEL, str)
            self.agy_model = self.app_settings.value("agy_model", DEFAULT_AGY_MODEL, str)
            model = self.agy_model if self.backend == "agy" else self.api_model
            self._log(f"Impostazioni salvate. Backend: {self.backend}; modello: {model}.")

    def _open_result(self) -> None:
        if self.result_path and not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.result_path))
        ):
            QMessageBox.warning(self, "Apertura non riuscita", str(self.result_path))

    def _open_folder(self) -> None:
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output_dir))):
            QMessageBox.warning(self, "Apertura non riuscita", str(self.output_dir))

    def _log(self, message: str) -> None:
        self.activity_hint.hide()
        self.log.show()
        self.log.append(message)
        scrollbar = self.log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.worker_process:
            answer = QMessageBox.question(
                self,
                "Elaborazione in corso",
                "Interrompere l'elaborazione e chiudere l'applicazione?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.No:
                event.ignore()
                return
            self._cancel_processing()
        event.accept()


def main() -> int:
    multiprocessing.freeze_support()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = QApplication(sys.argv)
    app.setApplicationName(APPLICATION)
    app.setOrganizationName(ORGANIZATION)
    icon_path = _asset_path("pytextsummer-icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    apply_style_sheet(app)
    app.styleHints().colorSchemeChanged.connect(lambda scheme: apply_style_sheet(app, scheme))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
