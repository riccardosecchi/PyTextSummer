# Contribuire a PyTextSummer

## Ambiente locale

Richiediamo Python 3.11 o successivo e consigliamo `uv`:

```bash
git clone https://github.com/riccardosecchi/PyTextSummer.git
cd PyTextSummer
uv sync --extra dev
```

Non inserire API key nel repository, nei test, negli screenshot o nei log. Per prove
manuali usa variabili d'ambiente oppure il portachiavi gestito dalla GUI.

## Quality gate

Ogni modifica deve superare:

```bash
uv run ruff format --check .
uv run ruff check .
QT_QPA_PLATFORM=offscreen uv run python -m unittest discover -v
```

Per modifiche al core aggiungi il test più piccolo che riproduce il comportamento. Le
chiamate Gemini nei test devono essere simulate: la suite non usa rete, quota o segreti.

## Principi del progetto

- Mantieni una sola pipeline PDF → Gemini → LaTeX.
- Preferisci libreria standard e API native alle astrazioni generiche.
- Non aggiungere dipendenze senza un caso d'uso attuale e misurabile.
- Gli errori mostrati all'utente devono spiegare problema e recupero senza esporre dati.
- Le scritture persistenti devono essere atomiche quando un'interruzione può corromperle.
- Aggiorna README, test e changelog quando cambia il comportamento pubblico.

## Pull request

Descrivi problema, soluzione, verifiche eseguite e impatto su privacy o compatibilità.
Mantieni le modifiche focalizzate; evita refactoring non collegati.
