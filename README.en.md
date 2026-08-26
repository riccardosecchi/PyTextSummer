<div align="center">
  <img src="public/summarizepy-wordmark.png" alt="SummarizePy — from PDFs to LaTeX summaries" width="860">
  <p><strong>Turn complex PDFs into structured LaTeX summaries with Gemini.</strong></p>
  <p>
    <a href="https://github.com/riccardosecchi/SummarizePy/actions/workflows/ci.yml"><img src="https://github.com/riccardosecchi/SummarizePy/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11 or newer">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0AAE8F" alt="MIT license"></a>
  </p>
  <p><a href="README.md">Italiano</a> · <strong>English</strong></p>
</div>

SummarizePy turns a PDF into a structured, compilable LaTeX summary with Gemini. It is
available as a PyQt desktop application and as a command-line tool.

The project follows one transparent pipeline: local extraction with PyMuPDF4LLM, one
Gemini generation, local validation, and an atomic write of the result.

## Features

- Digital and scanned PDFs, with automatic OCR when Tesseract is available.
- Complete `.tex` output preserving the source's structure, definitions, references,
  and examples.
- Optional PDF compilation through Tectonic or pdfLaTeX.
- Rotation of up to 10 API keys after quota or authorization errors.
- Optional Google sign-in through the Antigravity CLI (`agy`).
- API keys stored in the operating system's protected keyring by the GUI.
- No telemetry and no persisted intermediate artifacts.

> [!IMPORTANT]
> A generative model can omit details or produce invalid LaTeX. SummarizePy never
> changes the original PDF and keeps the `.tex` file even if compilation fails.

## Requirements

- Python 3.11 or newer.
- A [Gemini API key](https://aistudio.google.com/apikey) or a Google account enabled
  for Antigravity.
- [`uv`](https://docs.astral.sh/uv/) for the recommended reproducible installation.
- Tesseract with the correct language pack only for scanned PDFs.
- Tectonic or a LaTeX distribution only when PDF output is required.

The default model is the stable `gemini-3.6-flash`. Select another model in Settings or
through `GEMINI_MODEL`.

## Install and run

```bash
git clone https://github.com/riccardosecchi/SummarizePy.git
cd SummarizePy
uv sync
uv run summarizepy-gui
```

In the desktop app (whose interface is currently in Italian):

1. Open **Impostazioni** (Settings).
2. Choose an authentication method:
   - leave Antigravity disabled, add the API keys, and select **Verifica e salva**;
   - enable Antigravity and select **Installa e accedi con Google**. A terminal opens to
     install `agy` when needed and finish sign-in in the browser.
3. Select a PDF and the output directory.
4. Select **Genera il riassunto**.

The GUI stores keys in the native keyring: Keychain on macOS, Credential Locker on
Windows, and Secret Service on compatible Linux desktops.

## Command-line usage

The CLI reads credentials from the environment and does not save secrets to disk:

```bash
export GEMINI_API_KEY="your-api-key"
uv run summarizepy document.pdf --output ./output
```

To rotate several keys or compile the PDF as well:

```bash
export GEMINI_API_KEYS="first-key,second-key"
uv run summarizepy document.pdf --output ./output --pdf-output
```

Load the example environment in a shell with `set -a; source .env; set +a`. The app
does not parse `.env` files automatically, keeping one source of configuration.

## Operating limits

- PDF: up to 100 MB and 2,000 pages.
- Gemini API input: up to 900,000 tokens, counted before generation. Antigravity uses
  the limits of the selected model and plan.
- Gemini output: up to 65,536 tokens.

Split documents that exceed the safe context window. SummarizePy does not use a hidden
iterative pipeline that could lose or duplicate content.

## Privacy and security

- The PDF is opened and extracted locally.
- Extracted text is sent to Gemini. Do not process documents that you cannot share
  with the configured service.
- The GUI stores API keys in the system keyring. With Antigravity, installation, OAuth,
  and credentials are managed by `agy`.
- Keys are never included in logs.
- Compilation disables `shell-escape`, restricts TeX reads and writes, and rejects
  LaTeX commands that access external files.
- There is no telemetry, analytics, or additional upload.

See [SECURITY.md](SECURITY.md) to report a vulnerability.

## Architecture

There is one supported path:

```text
GUI / CLI
    → PDF validation and extraction with PyMuPDF4LLM
    → generation with Google Gen AI SDK or Antigravity CLI
    → validation and atomic write of the .tex document
    → optional local compilation with Tectonic or pdfLaTeX
```

The main components are:

- `summarizer.py`: domain logic, Gemini integration, validation, compilation, and CLI.
- `gemini_latex_gui.py`: PyQt interface and keyring access.
- `build.py`: macOS bundle, with optional signing and notarization.

## Development

```bash
uv sync --extra dev
uv run ruff format --check .
uv run ruff check .
QT_QPA_PLATFORM=offscreen uv run python -m unittest discover -v
```

The `uv.lock` lockfile is versioned. CI runs the same checks on Linux and macOS. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the full contribution guide.

## macOS build

Create an unsigned local build:

```bash
uv sync --extra dev
uv run python build.py
```

Create a distribution build with credentials already stored in Apple Keychain:

```bash
uv run python build.py \
  --codesign-identity "Developer ID Application: Name (TEAMID)" \
  --notary-profile "summarizepy-notary"
```

The result is written to `dist/SummarizePy.dmg`. The repository does not contain or
require signing credentials.

## Troubleshooting

**API key rejected** — verify the key in Google AI Studio, the selected model, and the
project quota. Invalid keys are reported individually.

**Antigravity sign-in failed** — reopen **Impostazioni** and select **Accedi di nuovo
con Google**. The terminal shows the error returned by `agy`.

**PDF contains no text** — install an OCR engine supported by PyMuPDF4LLM or use a PDF
with a selectable text layer.

**Compiler missing** — install Tectonic or a TeX distribution. The `.tex` file can
still be used in Overleaf.

**Keyring unavailable on Linux** — start a compatible Secret Service provider, such as
GNOME Keyring or KWallet, then reopen the app.

## License

[MIT](LICENSE)
