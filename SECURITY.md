# Sicurezza di SummarizePy

## Versioni supportate

La linea 2.x riceve correzioni di sicurezza. Le versioni precedenti usano SDK e modelli
non più supportati e devono essere aggiornate.

## Segnalare una vulnerabilità

Non aprire una issue pubblica con dettagli sfruttabili o credenziali. Usa una private
security advisory nel repository GitHub e includi:

- versione e sistema operativo;
- prerequisiti e passi minimi per riprodurre;
- impatto osservato;
- eventuale correzione proposta.

Non includere API key, documenti personali o output contenenti dati riservati.

## Confini di fiducia

- I PDF sono input non attendibile e vengono elaborati da PyMuPDF/PyMuPDF4LLM.
- Il testo estratto viene inviato all'API Gemini configurata dall'utente.
- L'output del modello è input non attendibile: viene validato prima della scrittura e
  della compilazione.
- La compilazione locale disabilita `shell-escape`, limita accesso al filesystem e avviene
  in una directory temporanea.
- Le API key della GUI risiedono nel portachiavi del sistema; la CLI usa variabili
  d'ambiente.

Queste misure riducono il rischio ma non trasformano TeX o un parser PDF in una sandbox
formalmente verificata. Elabora documenti ostili solo in un ambiente isolato.
