# Changelog di SummarizePy

## Unreleased

- Uniformato il nome del prodotto a SummarizePy e aggiornata l'identità grafica.
- Aggiunto Antigravity CLI come backend opzionale accanto alla Gemini API.
- Aggiunti installazione e accesso Google guidati dalla GUI tramite terminale.

## 2.0.0 - 2026-08-03

### Modifiche principali

- Sostituite quattro pipeline sovrapposte con un solo core testabile.
- Migrato dall'SDK Gemini legacy a `google-genai` GA e al modello stabile
  `gemini-3.6-flash`.
- Rimossi LangChain, Rich, Pillow e python-docx dalle dipendenze dirette; eliminati i
  wrapper applicativi Pydantic e Tenacity.
- Generazione LaTeX completata in una singola chiamata, con conteggio token reale.
- Aggiunte validazione dell'input, scrittura atomica e compilazione LaTeX senza
  auto-correzione AI.
- API key della GUI spostate nel portachiavi protetto del sistema.
- GUI resa asincrona, accessibile da tastiera e resiliente agli errori.
- Aggiunti packaging riproducibile, lockfile, test, lint, CI, licenza e policy di
  sicurezza.

### Incompatibilità

- Rimossi gli entry point legacy `advanced_processor.py`, `smart_summarizer.py`,
  `gemini_latex_summarizer.py` e `langchain_summarizer.py`.
- `.env` non viene più caricato implicitamente; la CLI usa variabili d'ambiente.
- L'output principale usa l'estensione `.tex` invece di `.txt`.
