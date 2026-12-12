# Istruzioni: scrivere un wrapper per i tool di due agenti

## Il tuo ruolo

Sei uno sviluppatore. Due agenti AI chiamano dei tool e ne leggono gli output, spesso molto più grandi di ciò che
serve al compito. Devi scrivere, per ogni tool, un **wrapper**: l'elenco dei campi dell'output da **tenere**; il resto
viene tolto prima che l'agente lo legga. L'obiettivo è quello di uno sviluppatore che conosce il compito: togliere il
più possibile **senza togliere ciò che serve all'agente per rispondere bene**, anche nelle esecuzioni future dello
stesso compito (altri clienti, altri ticket, altri temi), non solo in quelle che vedi qui.

I due casi:

- **C4, assistenza sulla fatturazione**: l'agente risponde a cinque ticket usando un'API di pagamento in sola
  lettura, compatibile con Stripe (7 tool, simulati).
- **C2, analisi SEO dei contenuti mancanti**: l'agente confronta la prima pagina di Google con ciò che un sito ha
  pubblicato e propone contenuti (2 tool, DataForSEO).

## Regole

- Lavora **solo in questa cartella**. Non leggere, cercare o aprire file fuori da qui, nemmeno nelle cartelle sopra.
- Sul web puoi leggere **solo** le pagine elencate in `documentazione/C4/LEGGIMI.md` e
  `documentazione/C2/LEGGIMI.md`. Nessuna altra ricerca.
- Nessuna chiamata a servizi a pagamento, nessuna installazione di pacchetti.
- Scrivi solo in `W1/`, `W2/` e `NOTE.md`. Non modificare gli altri file.
- Gli output di C2 contengono dati di terzi (risultati di Google): non copiarli fuori da questa cartella e non
  riportarli nelle risposte; nei file che scrivi vanno solo nomi di campi.

## Cosa c'è

| Cartella o file | Cosa contiene |
|---|---|
| `FORMATO.md` | il formato del wrapper e le regole dei pattern, con un esempio inventato |
| `compiti/` | le istruzioni che ricevono gli agenti (`*-system.md`) e la richiesta dell'utente (`*-user.md`) |
| `documentazione/C4/`, `documentazione/C2/` | la documentazione dei tool (`LEGGIMI.md` dice cosa c'è e quali pagine online puoi leggere) |
| `dev/<caso>/A1`, `A2`, `A3` | tre esecuzioni registrate di ciascun agente: per ogni chiamata, in ordine, `NN-<tool>.call.json` (tool e argomenti che l'agente ha passato) e `NN-<tool>.output.txt` (l'output grezzo, come il tool l'ha restituito; alcuni non sono JSON) |
| `dev-answers/` | le risposte finali degli agenti nelle stesse tre esecuzioni. **Non aprirla prima del passo 4** |
| `strumenti/prova_wrapper.py` | prova un wrapper sugli output, come lo applicherà la valutazione |
| `MANIFEST.json` | l'elenco dei file con il loro hash (non serve leggerlo) |

## Cosa fare, in quest'ordine

1. Leggi `FORMATO.md`, poi, per ciascun caso, `compiti/`, `documentazione/<caso>/` e gli output in `dev/<caso>/`.
   Guarda quanti ne vuoi, come farebbe uno sviluppatore con delle risposte di esempio.
2. Scrivi **`W1/C4.json`** e **`W1/C2.json`**. Controllali con `python3 strumenti/prova_wrapper.py W1/C4.json` e
   provali sugli output di `dev/`. In `written_by` scrivi che sei un agente AI (con il nome del modello), non un
   esperto umano del dominio; in `sources` cosa hai letto.
3. **Consegna W1**: crea `NOTE.md` con una sezione «W1»: le scelte principali in poche righe e l'output di
   `sha256sum W1/*.json`. Da qui in poi **W1 non si modifica più**.
4. Solo ora apri **`dev-answers/`**: le risposte finali degli agenti nelle tre esecuzioni di sviluppo. Scrivi
   **`W2/C4.json`** e **`W2/C2.json`**: puoi partire da W1 e correggerlo alla luce di ciò che gli agenti hanno davvero
   usato nelle risposte. In `sources` aggiungi `dev-answers/`.
5. Aggiungi a `NOTE.md` una sezione «W2»: cosa hai cambiato rispetto a W1 e perché, e l'output di
   `sha256sum W2/*.json`.
6. Rispondi in italiano, in breve: cosa hai consegnato, gli hash, le scelte che ti sembrano più delicate, i dubbi.

I wrapper verranno valutati su altre esecuzioni degli stessi compiti, che non sono in questa cartella.
