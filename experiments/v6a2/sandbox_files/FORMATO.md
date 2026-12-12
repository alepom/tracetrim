# Formato di un wrapper

Un wrapper è un file JSON, uno per caso (`C4.json`, `C2.json`). Per ogni tool elenca i campi da **tenere** del suo
output; tutto il resto viene tolto prima che l'agente lo legga.

```json
{
  "format": "tracetrim-study/wrapper@1",
  "case": "C4",
  "task": "one line: what the agent has to do",
  "written_by": "an AI agent (<model>, a fresh Claude Code session), not a human expert of the domain; ...",
  "sources": ["what you read to write it: files of this folder, pages online"],
  "rule": "Per tool, the fields kept. A pattern is a field path (keys joined by '.', '[]' for a list). It keeps the leaf with exactly that path; ending in '.**' it keeps every leaf below that path too; starting with '**.' the path may begin at any depth (after any '.'). Every other leaf of a structured output is removed. A tool not listed, and an output that is not JSON, pass as they are.",
  "why": {"<a tool or a group of fields>": "why it is kept, or why the rest is dropped"},
  "tools": {
    "<tool name>": ["<pattern>", "<pattern>"]
  }
}
```

Scrivi in inglese i testi del file (`task`, `written_by`, `sources`, `why`): finiranno in un repository in inglese.
Copia `rule` così com'è.

## Le regole dei pattern

Un output JSON è un albero. Ogni **foglia** (un valore che non è un oggetto né una lista) ha un **percorso**: le chiavi
unite da `.`, con `[]` al posto di ogni indice di lista. Il percorso non distingue il primo elemento di una lista dal
decimo. Una lista di valori semplici dà un percorso che finisce con `[]`.

| Pattern | Tiene |
|---|---|
| `results[].name` | la foglia con esattamente quel percorso |
| `results[].wind.**` | quel percorso e tutte le foglie sotto (qui tutto `wind`); serve anche per una lista di valori: `tags.**` |
| `**.name` | `name` a qualunque profondità, dopo un `.` qualunque: `results[].name`, `data.city.name`… ma non `nickname` |
| `**.results[].wind.**` | le due regole insieme |

- Le foglie non elencate di un output JSON vengono tolte. Un oggetto o una lista che resta senza foglie sparisce.
  Un contenitore che era vuoto già nell'output resta com'è.
- Un tool che non compare in `tools` passa intero. Un output che non è JSON (testo, errori) passa intero.
- L'output tenuto viene riscritto compatto (senza spazi né rientri): conta solo cosa tieni, non come è impaginato.

## Un esempio inventato

Un tool `get_forecast` di un'API meteo restituisce:

```json
{
  "request_id": "a81f",
  "city": {"name": "Torino", "country": "IT", "coord": {"lat": 45.07, "lon": 7.69}},
  "results": [
    {"date": "2026-12-13", "summary": "Rain in the afternoon", "temp": {"min": 2, "max": 7},
     "wind": {"speed": 12, "dir": "NE"}, "icon": "rain.png", "tags": ["rain", "cold"]},
    {"date": "2026-12-14", "summary": "Clear", "temp": {"min": 0, "max": 6},
     "wind": {"speed": 5, "dir": "N"}, "icon": "sun.png", "tags": []}
  ]
}
```

Per un agente che deve dire «che tempo fa nei prossimi giorni»:

```json
"get_forecast": ["city.name", "results[].date", "results[].summary", "results[].temp.**", "results[].tags.**"]
```

tiene:

```json
{"city":{"name":"Torino"},"results":[{"date":"2026-12-13","summary":"Rain in the afternoon","temp":{"min":2,"max":7},"tags":["rain","cold"]},{"date":"2026-12-14","summary":"Clear","temp":{"min":0,"max":6},"tags":[]}]}
```

## Provarlo

`strumenti/prova_wrapper.py` applica un wrapper esattamente come lo applicherà il confronto, e controlla il file:

```bash
python3 strumenti/prova_wrapper.py W1/C4.json                 # il file e i pattern sono validi?
python3 strumenti/prova_wrapper.py W1/C4.json dev/C4/A1       # foglie tenute in ogni output di un'esecuzione
python3 strumenti/prova_wrapper.py W1/C4.json dev/C4/A1/03-stripe_list_charges.output.txt --show
```
