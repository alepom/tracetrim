"""Tools in one language, answers in another (since 1.8).

Usage detection finds a value where the agent writes it again. A value the agent translates is not found: the reason
of a declined payment comes as an English sentence, the agent writes it in Italian, and the field looks unused. This
module finds where that can happen: the free-text fields that a projection removes while they are written in a
language other than the answer's. The report warns about them; the option `keep_foreign_text` keeps them.

The detector is the one measured in protocol v6b of the study (`experiments/v6b/language.py`, after its deviation 1;
tests/test_languages.py checks they are the same): deterministic, no dependency. Function words for English, Italian,
Spanish, French and German, and the script for Chinese.

  zh    at least 4 Han characters, and Han characters are at least 30% of its letters
  else  at least 4 words; the language with the most function words wins if it has at least 2 of them and at least
        1.5 times the next one; otherwise the text is undetermined (None)

A word is a piece of text between spaces made of letters only, once the punctuation around it is stripped; an
apostrophe or a hyphen splits it. URLs, hashes, identifiers, codes and numbers give no word: they are never free text.
Short texts (titles, labels) are undetermined; mixed texts go by their majority; other languages are not covered.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from typing import Callable

from .measure import removes
from .usage import leaves, parse_output

LANGUAGES = ("en", "it", "es", "fr", "de", "zh")
MIN_WORDS = 4
MIN_HITS = 2
MARGIN = 1.5
MIN_HAN, HAN_SHARE = 4, 0.30

# Function words only: articles, prepositions, conjunctions, pronouns, auxiliaries. A word in two lists counts for both;
# the words that only one language has decide.
FUNCTION_WORDS = {
    "en": """the and of to in is are was were for with on that this these those it be by from as at or an not your you
             has have had will would can could which their our we its they there been but if than then into about""",
    "it": """il lo la gli le di del della dei degli delle dello che e è per con non una un sono nel nella nei negli alla
             alle al ai dal dalla dai come più anche questo questa questi queste ma si se ha hanno essere tra sul sulla
             già può sua suo loro ci ne quando stato stata stati dopo""",
    "es": """el los las de del que y en un una es por con para no se su sus al lo como más pero son este esta estos
             está entre también muy hay ser fue han cuando sobre""",
    "fr": """le la les de des du et un une est en que qui pour dans pas sur au aux avec ce cette ces il elle ils sont ne
             plus par nous vous ou mais être été leur leurs son sa ses""",
    "de": """der die das und ist nicht mit den dem des ein eine einer eines zu von auf für im sich auch es sind wird
             werden oder bei als wie aus nach dass wir sie ihr ihre zum zur über wurde wurden wegen hat haben kann
             noch nur um war einen einem kein keine""",
}
WORDS = {lang: frozenset(ws.split()) for lang, ws in FUNCTION_WORDS.items()}
_EDGE = "".join(sorted(set(".,;:!?()[]{}<>\"'«»“”‘’…*`#|~")))
_SPLIT = re.compile(r"['’-]")
_HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")


def words(text: str) -> list[str]:
    out = []
    for tok in text.lower().split():
        tok = tok.strip(_EDGE)
        parts = _SPLIT.split(tok) if tok else []
        if parts and all(p.isalpha() for p in parts if p):
            out += [p for p in parts if p]
    return out


def is_free_text(text: str) -> bool:
    """Long enough to have a language: at least 4 words, or 4 Han characters."""
    return len(_HAN.findall(text)) >= MIN_HAN or len(words(text)) >= MIN_WORDS


def detect(text: str) -> str | None:
    """The language of a text, or None when it cannot be told (see the module's rules)."""
    if not isinstance(text, str) or not text:
        return None
    han = len(_HAN.findall(text))
    letters = sum(ch.isalpha() for ch in text)
    if han >= MIN_HAN and letters and han / letters >= HAN_SHARE:
        return "zh"
    ws = words(text)
    if len(ws) < MIN_WORDS:
        return None
    scores = sorted(((sum(w in WORDS[lang] for w in ws), lang) for lang in WORDS), reverse=True)
    (best, lang), (second, _) = scores[0], scores[1]
    if best < MIN_HITS or best < MARGIN * second:
        return None
    return lang


def answer_text(trace) -> str:
    """The run's final messages. A JSON message is read as its string values: its keys and identifiers say nothing of
    the language it is written in."""
    parts = []
    for e in trace.events:
        if e.kind != "message" or not e.text:
            continue
        t = e.text.strip()
        p = parse_output(t)
        if p is None and "{" in t and "}" in t:       # JSON inside a code fence, or after a few words
            p = parse_output(t[t.index("{"): t.rindex("}") + 1])
        parts += [v for _, v in leaves(p) if isinstance(v, str)] if isinstance(p, (dict, list)) else [t]
    return "\n".join(parts)


def _majority(langs) -> tuple[str | None, float]:
    c = Counter(x for x in langs if x)
    if not c:
        return None, 0.0
    (top, n), *rest = c.most_common()
    if rest and rest[0][1] == n:
        return None, n / sum(c.values())
    return top, n / sum(c.values())


def removal(projection, trimmed=None, kept: dict[str, set[str]] | None = None) -> Callable[[str, str], bool]:
    """Whether a field leaves a tool's output: the tool is trimmed (`trimmed`, by default every tool the projection
    covers), the projection removes the field (`tracetrim.measure.removes`), and nothing keeps it (`kept`: fields
    kept by hand, `{tool: {path}}`)."""
    tools = set(projection.keep) if trimmed is None else set(trimmed) & set(projection.keep)
    kept = kept or {}

    def removed(tool: str, path: str) -> bool:
        return tool in tools and path not in kept.get(tool, ()) and removes(projection, tool, path)
    return removed


def run(trace, removed: Callable[[str, str], bool], count) -> dict:
    """One run: the answer's language, the language of the tools' free texts, and the free-text fields removed while
    written in another language than the answer, keyed `(tool, path)`, with their values and tokens. Paths and counts
    only, never a value. (A pair, not a string: a tool name or a path may hold any character, `:` included.)"""
    answer = detect(answer_text(trace))
    field_langs = defaultdict(list)          # (tool, path) -> languages of its free-text values
    free_values = defaultdict(list)          # (tool, path) -> tokens of each of its free-text values
    all_langs = []
    removed_fields = set()
    removed_tokens = 0
    for e in trace.events:
        if e.kind != "call" or e.output is None:
            continue
        p = parse_output(e.output)
        if not isinstance(p, (dict, list)):
            continue
        for path, v in leaves(p):
            key = (e.tool, path)
            if removed(e.tool, path):
                removed_fields.add(key)
                removed_tokens += count(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
            if isinstance(v, str) and is_free_text(v):
                lang = detect(v)
                all_langs.append(lang)
                field_langs[key].append(lang)
                free_values[key].append(count(v))
    tools_lang, share = _majority(all_langs)
    lang_of = {k: _majority(field_langs[k])[0] for k in free_values if k in removed_fields}
    foreign = {k: {"language": lang, "values": len(free_values[k]), "tokens": sum(free_values[k])}
               for k, lang in sorted(lang_of.items()) if answer and lang and lang != answer}
    # A run with an answer: any final message, even one with no text to judge (a JSON of numbers), as learning counts
    # it (REVISIONE-18, minor 6); its language is then undetermined.
    answered = any(e.kind == "message" and (e.text or "").strip() for e in trace.events)
    return {"answered": answered, "answer_language": answer, "tools_language": tools_lang,
            "tools_language_share": share,
            "removed_tokens": removed_tokens, "foreign_removed_fields": foreign}


def summarise(traces, removed: Callable[[str, str], bool], count) -> dict:
    """The report's section (since 1.8): over the runs given that have an answer (those automatic mode learns from), the
    answers' languages and every free-text field removed while written in another language, with the runs it was
    so in, its values and tokens; and the share of those tokens among everything removed in those runs."""
    runs = [r for r in (run(t, removed, count) for t in traces) if r["answered"]]
    fields: dict[str, dict] = {}
    for r in runs:
        for (tool, path), f in r["foreign_removed_fields"].items():
            e = fields.setdefault((tool, path), {"tool": tool, "field": path, "languages": Counter(), "runs": 0,
                                        "values": 0, "tokens": 0})
            e["languages"][f["language"]] += 1
            e["runs"] += 1
            e["values"] += f["values"]
            e["tokens"] += f["tokens"]
    flagged = [r for r in runs if r["foreign_removed_fields"]]
    removed_tokens = sum(r["removed_tokens"] for r in flagged)
    foreign_tokens = sum(f["tokens"] for r in flagged for f in r["foreign_removed_fields"].values())
    out = []
    for e in sorted(fields.values(), key=lambda e: (-e["runs"], e["tool"], e["field"])):
        e["language"] = e.pop("languages").most_common(1)[0][0]
        out.append(e)
    return {
        "runs": len(runs),
        "answers": dict(Counter(r["answer_language"] or "undetermined" for r in runs)),
        "runs_with_foreign_removed": len(flagged),
        "foreign_tokens": foreign_tokens,
        "removed_tokens": removed_tokens,
        "share": foreign_tokens / removed_tokens if removed_tokens else 0.0,
        "fields": out,
    }


def fields_of(summary: dict) -> dict[str, list[str]]:
    """`{tool: [field, ...]}` of a summary: what `keep_foreign_text` keeps."""
    out: dict[str, list[str]] = {}
    for f in summary.get("fields", []):
        out.setdefault(f["tool"], []).append(f["field"])
    return {t: sorted(fs) for t, fs in sorted(out.items())}
