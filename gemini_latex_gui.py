"""PyQt desktop interface for PyTextSummer."""

from __future__ import annotations

import json
import logging
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import keyring
import pymupdf
from keyring.errors import KeyringError
from PyQt6.QtCore import QSettings, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QCloseEvent,
    QDesktopServices,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QKeyEvent,
    QMouseEvent,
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

STYLE_SHEET = """
QWidget {
    color: #f0f6fc;
    font-size: 14px;
}
QMainWindow, QDialog { background: #0d1117; }
QLabel[muted="true"] { color: #b1bac4; }
QLabel[tone="success"] { color: #56d364; }
QLabel[tone="error"] { color: #ff7b72; }
QLabel[tone="warning"] { color: #e3b341; }
QLineEdit, QComboBox, QListWidget, QTextEdit {
    background: #161b22;
    border: 1px solid #3d444d;
    border-radius: 7px;
    padding: 9px 11px;
    selection-background-color: #1f6feb;
}
QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTextEdit:focus {
    border: 2px solid #58a6ff;
}
QComboBox::drop-down { border: 0; width: 28px; }
QPushButton {
    background: #1f6feb;
    border: 1px solid #1f6feb;
    border-radius: 7px;
    color: white;
    min-height: 40px;
    padding: 0 16px;
    font-weight: 600;
}
QPushButton:hover { background: #1158c7; border-color: #1158c7; }
QPushButton:pressed { background: #0d419d; border-color: #0d419d; }
QPushButton:focus { border: 2px solid #f0f6fc; }
QPushButton:disabled { background: #21262d; border-color: #30363d; color: #8c959f; }
QPushButton[role="secondary"] {
    background: #21262d;
    border-color: #3d444d;
    color: #f0f6fc;
}
QPushButton[role="secondary"]:hover { background: #30363d; border-color: #6e7681; }
QPushButton[role="secondary"]:disabled {
    background: #161b22; border-color: #30363d; color: #6e7681;
}
QPushButton[role="danger"] {
    background: transparent;
    border-color: #6e3030;
    color: #ff7b72;
}
QPushButton[role="danger"]:hover { background: #3c1e22; border-color: #ff7b72; }
QFrame#dropZone {
    background: #161b22;
    border: 2px dashed #3d444d;
    border-radius: 10px;
}
QFrame#dropZone:hover, QFrame#dropZone:focus { border-color: #58a6ff; background: #172235; }
QFrame#dropZone[state="active"] { border-style: solid; border-color: #58a6ff; background: #172235; }
QFrame#dropZone[state="selected"] {
    border-style: solid; border-color: #238636; background: #14251b;
}
QProgressBar {
    background: #21262d;
    border: 0;
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
    text-align: center;
}
QProgressBar::chunk { background: #1f6feb; border-radius: 4px; }
QCheckBox { spacing: 9px; }
QCheckBox::indicator { width: 18px; height: 18px; }
QCheckBox::indicator:unchecked { border: 1px solid #6e7681; background: #161b22; }
QCheckBox::indicator:checked { border: 1px solid #1f6feb; background: #1f6feb; }
"""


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


class ProcessingThread(QThread):
    progress = pyqtSignal(str, int)
    succeeded = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(
        self,
        input_file: Path,
        output_dir: Path,
        settings: Settings,
        create_pdf: bool,
    ) -> None:
        super().__init__()
        self.input_file = input_file
        self.output_dir = output_dir
        self.settings = settings
        self.create_pdf = create_pdf

    def run(self) -> None:
        try:
            result = Summarizer(self.settings, self.progress.emit).process(
                self.input_file, self.output_dir
            )
            pdf_path: Path | None = None
            if self.create_pdf:
                self.progress.emit("Compilazione del PDF…", 95)
                pdf_path = compile_latex(result.tex_path)
            self.succeeded.emit(result, pdf_path)
        except PyTextSummerError as error:
            self.failed.emit(str(error))
        except Exception:
            LOGGER.exception("Unexpected processing failure")
            self.failed.emit("Errore inatteso. Controlla il log dell'applicazione e riprova.")


class ApiKeyTestThread(QThread):
    checked = pyqtSignal(int, bool, str)
    completed = pyqtSignal(bool)

    def __init__(self, api_keys: tuple[str, ...], model: str) -> None:
        super().__init__()
        self.api_keys = api_keys
        self.model = model

    def run(self) -> None:
        all_valid = True
        for index, api_key in enumerate(self.api_keys):
            try:
                verify_api_key(api_key, self.model)
                self.checked.emit(index, True, "Valida")
            except PyTextSummerError as error:
                all_valid = False
                self.checked.emit(index, False, str(error))
        self.completed.emit(all_valid)


class DropZone(QFrame):
    file_selected = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._selected = False
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Seleziona un file PDF")
        self.setMinimumHeight(150)
        _set_property(self, "state", "idle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title = QLabel("Scegli un PDF")
        title_font = self.title.font()
        title_font.setPointSize(16)
        title_font.setBold(True)
        self.title.setFont(title_font)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        self.detail = QLabel("Trascinalo qui oppure premi Invio per sfogliare")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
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

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.choose_file()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space}:
            self.choose_file()
            return
        super().keyPressEvent(event)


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
        self.test_thread: ApiKeyTestThread | None = None
        self.agy_auth_marker: Path | None = None
        self.agy_auth_timer = QTimer(self)
        self.agy_auth_timer.timeout.connect(self._check_agy_login)
        self.setWindowTitle("Impostazioni Gemini")
        self.setMinimumSize(560, 660)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(14)

        title = QLabel("Connessione a Gemini")
        title_font = title.font()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title.setFont(title_font)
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
        self.key_list.setMinimumHeight(150)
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
        _set_property(self.status, "muted", "true")
        layout.addWidget(self.status)

        button_row = QHBoxLayout()
        cancel_button = QPushButton("Annulla")
        cancel_button.setProperty("role", "secondary")
        cancel_button.clicked.connect(self.reject)
        button_row.addWidget(cancel_button)
        button_row.addStretch()

        self.save_button = QPushButton("Verifica e salva")
        self.save_button.clicked.connect(self._verify_and_save)
        button_row.addWidget(self.save_button)
        layout.addLayout(button_row)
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

    def _update_backend_ui(self, use_agy: bool) -> None:
        for widget in (self.key_list, self.key_input, self.add_button, self.remove_button):
            widget.setEnabled(not use_agy)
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

        self.save_button.setEnabled(False)
        self.key_list.setEnabled(False)
        self._show_status(f"Verifica di {len(api_keys)} chiavi in corso…", "warning")
        self.test_thread = ApiKeyTestThread(api_keys, model)
        self.test_thread.checked.connect(self._on_key_checked)
        self.test_thread.completed.connect(self._on_verification_complete)
        self.test_thread.start()

    def _on_key_checked(self, index: int, valid: bool, message: str) -> None:
        item = self.key_list.item(index)
        api_key = item.data(Qt.ItemDataRole.UserRole)
        item.setText(self._masked_label(api_key, "Valida" if valid else message))

    def _on_verification_complete(self, all_valid: bool) -> None:
        self.save_button.setEnabled(True)
        self.key_list.setEnabled(True)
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
        _set_property(self.status, "tone", tone)

    def reject(self) -> None:
        if self.test_thread and self.test_thread.isRunning():
            self._show_status("Attendi la fine della verifica prima di chiudere.", "warning")
            return
        self.agy_auth_timer.stop()
        super().reject()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.app_settings = QSettings(ORGANIZATION, APPLICATION)
        self.input_file: Path | None = None
        self.result_path: Path | None = None
        self.worker: ProcessingThread | None = None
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
        self.setMinimumSize(760, 680)
        self.resize(900, 780)
        self._setup_ui()
        if self.startup_error:
            self._log(self.startup_error)

    def _setup_ui(self) -> None:
        container = QWidget()
        self.setCentralWidget(container)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(18)

        header = QHBoxLayout()
        heading_group = QVBoxLayout()
        heading_group.setSpacing(3)
        title = QLabel("PyTextSummer")
        title_font = title.font()
        title_font.setPointSize(23)
        title_font.setBold(True)
        title.setFont(title_font)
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
        output_font = output_label.font()
        output_font.setBold(True)
        output_label.setFont(output_font)
        layout.addWidget(output_label)

        output_row = QHBoxLayout()
        self.output_input = QLineEdit(str(self.output_dir))
        self.output_input.setAccessibleName("Cartella di output")
        output_row.addWidget(self.output_input)
        browse_button = QPushButton("Sfoglia")
        browse_button.setProperty("role", "secondary")
        browse_button.clicked.connect(self._select_output)
        output_row.addWidget(browse_button)
        layout.addLayout(output_row)

        self.create_pdf = QCheckBox("Compila anche il PDF con Tectonic o pdfLaTeX")
        self.create_pdf.setToolTip(
            "Il file .tex viene sempre conservato, anche se la compilazione fallisce."
        )
        layout.addWidget(self.create_pdf)

        self.process_button = QPushButton("Genera il riassunto")
        self.process_button.setMinimumHeight(48)
        self.process_button.setEnabled(False)
        self.process_button.clicked.connect(self._start_processing)
        layout.addWidget(self.process_button)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.status = QLabel("Seleziona un PDF per iniziare.")
        self.status.setWordWrap(True)
        _set_property(self.status, "muted", "true")
        layout.addWidget(self.status)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setAccessibleName("Registro elaborazione")
        self.log.setMinimumHeight(120)
        self.log.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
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
        self.worker = ProcessingThread(
            self.input_file,
            self.output_dir,
            settings,
            self.create_pdf.isChecked(),
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.succeeded.connect(self._on_success)
        self.worker.failed.connect(self._on_failure)
        self.worker.start()

    def _set_busy(self, busy: bool) -> None:
        self.process_button.setEnabled(not busy)
        self.settings_button.setEnabled(not busy)
        self.drop_zone.setEnabled(not busy)
        self.output_input.setEnabled(not busy)
        self.create_pdf.setEnabled(not busy)
        self.progress.setVisible(busy)
        if busy:
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.process_button.setText("Generazione in corso…")
        else:
            self.process_button.setText("Genera il riassunto")

    def _on_progress(self, message: str, percent: int) -> None:
        self.progress.setValue(max(0, percent))
        self.status.setText(message)
        _set_property(self.status, "tone", "warning")
        self._log(message)

    def _on_success(self, result: SummaryResult, pdf_path: Path | None) -> None:
        self._set_busy(False)
        self.result_path = pdf_path or result.tex_path
        self.open_result_button.setEnabled(True)
        self.open_folder_button.setEnabled(True)
        self.status.setText("Riassunto completato e salvato.")
        _set_property(self.status, "tone", "success")
        usage = "quota Antigravity" if self.backend == "agy" else f"{result.input_tokens:,} token"
        self._log(
            f"Completato: {result.pages:,} pagine, {usage}, {result.elapsed_seconds:.1f} secondi."
        )
        self._log(f"Risultato: {self.result_path}")
        QMessageBox.information(
            self,
            "Riassunto completato",
            f"Il risultato è stato salvato in:\n{self.result_path}",
        )

    def _on_failure(self, message: str) -> None:
        self._set_busy(False)
        self.status.setText(message)
        _set_property(self.status, "tone", "error")
        self._log(f"Errore: {message}")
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
        if self.result_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.result_path)))

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output_dir)))

    def _log(self, message: str) -> None:
        self.log.append(message)
        scrollbar = self.log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.worker and self.worker.isRunning():
            QMessageBox.information(
                self,
                "Elaborazione in corso",
                "Attendi il completamento prima di chiudere l'applicazione.",
            )
            event.ignore()
            return
        event.accept()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = QApplication(sys.argv)
    app.setApplicationName(APPLICATION)
    app.setOrganizationName(ORGANIZATION)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE_SHEET)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
