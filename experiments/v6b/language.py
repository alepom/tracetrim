"""Which language a text is in: deterministic, no dependency, for protocol v6b.

Frequent function words for English, Italian, Spanish, French and German, and the script for Chinese. A text is
judged only when it says enough:

  zh    at least 4 Han characters, and Han characters are at least 30% of its letters
  else  at least 4 words; the language with the most function words wins if it has at least 2 of them and at least
        1.5 times the next one; otherwise the text is undetermined (None)

A word is a piece of text between spaces made of letters only, once the punctuation around it is stripped; an
apostrophe or a hyphen splits it (`n'a`, `e-mail`). A piece with a digit, an underscore, a slash, a colon, a dot or
any other sign inside is not a word: URLs, hashes, identifiers, codes (`insufficient_funds`) and numbers give no word,
so they are never free text and never have a language. (Deviation 1 of protocol v6b: the frozen version split them
into runs of letters, and `hl=it` in a URL or `not_subject_to_tax` read as words.)

Limits, declared: short texts (titles, labels, three-word descriptions) are undetermined; a text mixing two
languages is judged by its majority, or not at all; languages outside the six are undetermined or, if they share
function words with one of them, may be misjudged (Portuguese as Spanish, for instance).
"""
from __future__ import annotations

import re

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
