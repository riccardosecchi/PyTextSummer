<div align="center">
  <img src="public/summarizepy-wordmark.png" alt="SummarizePy — da PDF a riassunti LaTeX" width="860">
  <p><strong>Trasforma PDF complessi in riassunti LaTeX strutturati con Gemini.</strong></p>
  <p>
    <a href="https://github.com/riccardosecchi/SummarizePy/actions/workflows/ci.yml"><img src="https://github.com/riccardosecchi/SummarizePy/actions/workflows/ci.yml/badge.svg" alt="Stato CI"></a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11 o successivo">
    <a href="LICENSE"><img src="https://img.shields.io/badge/licenza-MIT-0AAE8F" alt="Licenza MIT"></a>
  </p>
  <p><strong>Italiano</strong> · <a href="README.en.md">English</a></p>
</div>

SummarizePy trasforma un PDF in un riassunto strutturato e compilabile in LaTeX usando
Gemini. È disponibile come applicazione desktop PyQt e come comando da terminale.

Il progetto privilegia un flusso semplice e verificabile: estrazione locale con
PyMuPDF4LLM, una singola generazione con Gemini, validazione locale e scrittura atomica
del risultato.

## Funzionalità

- PDF digitali e scansionati, con OCR automatico quando Tesseract è disponibile.
- Output `.tex` completo, con struttura, definizioni, riferimenti ed esempi presenti
  nella fonte.
- Compilazione PDF opzionale tramite Tectonic o pdfLaTeX.
- Fino a 10 API key con rotazione automatica per errori di quota o autorizzazione.
- Accesso Google opzionale tramite il CLI ufficiale Antigravity (`agy`).
- API key conservate nel portachiavi protetto del sistema dalla GUI.
- Nessuna telemetria e nessun artefatto intermedio persistente.

> [!IMPORTANT]
> Un modello generativo può omettere dettagli o produrre LaTeX non valido. SummarizePy
> non modifica mai il PDF originale e conserva il `.tex` anche se la compilazione fallisce.

## Requisiti

- Python 3.11 o successivo.
- Una [Gemini API key](https://aistudio.google.com/apikey) oppure un account Google
  abilitato ad Antigravity.
- [`uv`](https://docs.astral.sh/uv/) consigliato per installazione riproducibile.
- Tesseract con il language pack corretto solo per PDF scansionati.
- Tectonic o una distribuzione LaTeX solo se vuoi produrre anche il PDF.

Il modello predefinito è il modello stabile `gemini-3.6-flash`. Puoi selezionarne un
altro dalle Impostazioni o tramite `GEMINI_MODEL`.

## Installazione e avvio

```bash
git clone https://github.com/riccardosecchi/SummarizePy.git
cd SummarizePy
uv sync
uv run summarizepy-gui
```

Nella GUI:

1. Apri **Impostazioni**.
2. Scegli una modalità:
   - lascia disattivata la checkbox Antigravity, aggiungi le API key e premi
     **Verifica e salva**;
   - attiva Antigravity e premi **Installa e accedi con Google**. Si apre un terminale
     che installa `agy` se manca e completa il login nel browser.
3. Seleziona un PDF e la cartella di output.
4. Premi **Genera il riassunto**.

Le chiavi vengono salvate tramite il portachiavi nativo: Keychain su macOS, Credential
Locker su Windows e Secret Service sui desktop Linux compatibili.

## Uso da terminale

La CLI legge le credenziali dall'ambiente e non salva segreti su disco:

```bash
export GEMINI_API_KEY="la-tua-api-key"
uv run summarizepy documento.pdf --output ./output
```

Per ruotare più chiavi o compilare anche il PDF:

```bash
export GEMINI_API_KEYS="prima-chiave,seconda-chiave"
uv run summarizepy documento.pdf --output ./output --pdf-output
```

Puoi caricare il file di esempio nella shell con `set -a; source .env; set +a`. L'app
non legge automaticamente `.env`, evitando parser e fonti di configurazione duplicate.

## Limiti operativi

- PDF: massimo 100 MB e 2.000 pagine.
- Input Gemini API: massimo 900.000 token, con conteggio effettuato prima della
  generazione. Antigravity applica i limiti del modello e del piano selezionati.
- Output Gemini: massimo 65.536 token.

Se un documento supera il contesto sicuro, dividilo in più PDF. SummarizePy non usa una
pipeline iterativa nascosta che potrebbe perdere o duplicare contenuto.

## Privacy e sicurezza

- Il PDF viene aperto ed estratto localmente.
- Il testo estratto viene inviato a Gemini: non elaborare documenti che non puoi
  condividere con il servizio configurato.
- La GUI memorizza le API key nel portachiavi del sistema. Con Antigravity,
  installazione, OAuth e credenziali sono gestiti dal CLI ufficiale `agy`.
- Le chiavi non vengono incluse nei log.
- La compilazione disabilita `shell-escape`, limita letture e scritture di TeX e rifiuta
  comandi LaTeX che accedono a file esterni.
- Non sono presenti telemetria, analytics o upload aggiuntivi.

Consulta [SECURITY.md](SECURITY.md) per segnalare vulnerabilità.

## Architettura

Il percorso supportato è unico:

```text
GUI / CLI
    → validazione ed estrazione PDF con PyMuPDF4LLM
    → generazione con Google Gen AI SDK oppure Antigravity CLI
    → validazione e scrittura atomica del documento .tex
    → compilazione locale opzionale con Tectonic o pdfLaTeX
```

I componenti principali sono:

- `summarizer.py`: dominio, integrazione Gemini, validazione, compilazione e CLI.
- `gemini_latex_gui.py`: interfaccia PyQt e accesso al portachiavi.
- `build.py`: bundle macOS, firma e notarizzazione opzionali.

## Sviluppo

```bash
uv sync --extra dev
uv run ruff format --check .
uv run ruff check .
QT_QPA_PLATFORM=offscreen uv run python -m unittest discover -v
```

Il lockfile `uv.lock` è versionato. La CI esegue gli stessi controlli su Linux e macOS.
Le linee guida complete sono in [CONTRIBUTING.md](CONTRIBUTING.md).

## Build macOS

Build locale non firmata:

```bash
uv sync --extra dev
uv run python build.py
```

Build per distribuzione, usando credenziali già presenti nel portachiavi Apple:

```bash
uv run python build.py \
  --codesign-identity "Developer ID Application: Nome (TEAMID)" \
  --notary-profile "summarizepy-notary"
```

Il risultato viene scritto in `dist/SummarizePy.dmg`. Il repository non contiene né
richiede credenziali di firma.

## Risoluzione dei problemi

**API key rifiutata** — verifica la chiave in Google AI Studio, il modello selezionato e
la quota del progetto. Le chiavi non valide vengono indicate singolarmente.

**Accesso Antigravity non riuscito** — riapri le Impostazioni e premi **Accedi di nuovo
con Google**. Il terminale mostra l'errore restituito da `agy`.

**PDF senza testo** — installa un motore OCR supportato da PyMuPDF4LLM oppure usa un PDF
con livello testuale selezionabile.

**Compilatore assente** — installa Tectonic oppure una distribuzione TeX. Puoi comunque
usare il file `.tex` su Overleaf.

**Portachiavi non disponibile su Linux** — avvia un servizio Secret Service compatibile,
ad esempio GNOME Keyring o KWallet, quindi riapri l'app.

## Licenza

[MIT](LICENSE)
