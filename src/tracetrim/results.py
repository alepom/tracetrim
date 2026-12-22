"""Where the data of an MCP result are, when they are not the JSON of its text (1.9, `--structured`, off by default).

Until 1.8 the proxy read one form only: a text that is JSON. Real servers also use two others (measured in
docs/measures-mcp-servers.md):

- `sentence`: the text says "Found 2 trips." and the fields are in `structuredContent`;
- `embedded`: the same data twice, in `structuredContent` and inside the text, after a preamble or as a JSON string
  under some key. One copy trimmed alone would save nothing: the other would carry everything back.

`read` recognises them and gives the data as one JSON output, which the engine learns from and trims like any other;
`Reading.write` puts the trimmed data back where they were. When it is not sure (two copies that differ, a text that
tells the same data in prose, a page wrapped in one field) it says nothing, and the result goes on as the server sent
it. Blocks that are not text are never touched.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from .projection import dumps
from .usage import leaves, parse_output

# A text up to this share of the data it goes with is a sentence about them; a longer one tells them again.
SENTENCE_SHARE = 0.25
STARTS_TRIED = 20                # places in a text where an embedded JSON may start


def is_page(data) -> bool:
    """A text wrapped in a field or two ({"result": a page}): prose, with no fields to choose from."""
    ls = [v for _, v in leaves(data)]
    return len(ls) <= 2 and any(isinstance(v, str) and len(v) > 0.8 * len(dumps(data, True)) - 60 for v in ls)


def _embedded(text: str):
    """(start, end, value) of the first JSON object or list with something in it inside a text, or None."""
    decoder, tried = json.JSONDecoder(), 0
    for i, ch in enumerate(text):
        if ch not in "{[":
            continue
        tried += 1
        if tried > STARTS_TRIED:
            return None
        try:
            value, n = decoder.raw_decode(text[i:])
        except ValueError:
            continue
        if isinstance(value, (dict, list)) and value:
            return i, i + n, value
    return None


def _open(value):
    """A JSON string opened, when it holds an object or a list."""
    if isinstance(value, str) and value[:1] in "{[" or isinstance(value, str) and value.lstrip()[:1] in ("{", "["):
        try:
            v = json.loads(value)
        except ValueError:
            return None
        return v if isinstance(v, (dict, list)) else None
    return None


def _match(value, data):
    """{key of the embedded value: (key of the data, written as a string)} for every container of `data`, `True` when
    the two are the same, None when some data of `structuredContent` are not in the text as they are."""
    if value == data:
        return True
    if not (isinstance(value, dict) and isinstance(data, dict)):
        return None
    wanted = [k for k, v in data.items() if isinstance(v, (dict, list)) and v]
    found = {}
    for k in wanted:
        for name, v in value.items():
            if name not in found and (v == data[k] or _open(v) == data[k]):
                found[name] = (k, isinstance(v, str))
                break
        else:
            return None
    return found or None


@dataclass(frozen=True)
class Reading:
    form: str                    # "sentence" | "embedded"
    data: object                 # the data, as in `structuredContent`
    block: int = -1              # embedded: the text block that holds the copy, and where
    span: tuple[int, int] = (0, 0)
    value: object = None         # ... the embedded value, and how its keys map to those of the data
    names: object = None

    def write(self, texts: list[str], trimmed, notice: str, compact: bool = True) -> list[str]:
        """The text blocks with the trimmed data in place of the embedded copy, and the notice after the block that
        speaks of them (the first one, for a sentence)."""
        out = list(texts)
        if self.form == "sentence":
            out[0] = out[0] + notice
            return out
        if self.names is True:
            new = trimmed
        else:
            new = {}
            for k, v in self.value.items():
                if k in self.names:
                    key, as_text = self.names[k]
                    new[k] = dumps(trimmed.get(key), compact) if as_text else trimmed.get(key)
                elif not (k in self.data and self.data[k] == v and k not in trimmed):
                    new[k] = v           # a value both copies carry goes away from both
        a, b = self.span
        out[self.block] = texts[self.block][:a] + dumps(new, compact) + texts[self.block][b:] + notice
        return out


def read(texts: list[str], structured) -> Reading | None:
    """The data of a result whose text is not JSON, or None: nothing to read, or not sure."""
    if not isinstance(structured, (dict, list)) or not structured or not texts or is_page(structured):
        return None
    if not any(isinstance(v, (dict, list)) and v for v in (structured.values() if isinstance(structured, dict)
                                                           else structured)):
        return None                                  # a few values: nothing worth a cut
    for n, text in enumerate(texts):
        at = _embedded(text)
        if at is not None:
            names = _match(at[2], structured)
            if names is not None:
                return Reading("embedded", structured, n, at[:2], at[2], names)
    if sum(map(len, texts)) <= SENTENCE_SHARE * len(dumps(structured, True)):
        return Reading("sentence", structured)
    return None


def unread(traces, count) -> list[dict]:
    """Per tool, the recorded calls whose fields the proxy passed on without reading them (`beside` of the trace holds
    a structured copy that `read` recognises), heaviest first: what `--structured` would learn from and trim."""
    found: dict[str, list[int]] = {}
    for t in traces:
        for e in t.calls:
            data = parse_output(e.beside) if e.beside else None
            if isinstance(data, (dict, list)) and read([e.output], data) is not None:
                n = found.setdefault(e.tool, [0, 0])
                n[0] += 1
                n[1] += count(dumps(data, True))
    return [{"tool": tool, "calls": n, "tokens": size} for tool, (n, size) in sorted(found.items(), key=lambda x: -x[1][1])]


SERVER_TEXT = 200                # characters: from here a string is a text, not a value


def server_texts(traces) -> dict[str, set[str]]:
    """{tool: fields} that hold a text the server writes for the model: a long string at the top of the result, beside
    the data, word for word the same in every call that has it (two at least). The agent never writes it again, so
    learning would take it for unused; but how to present the results, or a condition of use, is not a field of the
    data (1.9)."""
    texts: dict[tuple[str, str], list[str]] = {}
    for t in traces:
        for e in t.calls:
            data = parse_output(e.output)
            if not isinstance(data, dict) or not any(isinstance(v, (dict, list)) and v for v in data.values()):
                continue
            for k, v in data.items():
                if isinstance(v, str) and len(v) >= SERVER_TEXT:
                    texts.setdefault((e.tool, k), []).append(v)
    out: dict[str, set[str]] = {}
    for (tool, k), seen in texts.items():
        if len(seen) >= 2 and len(set(seen)) == 1:
            out.setdefault(tool, set()).add(k)
    return out


def keep_server_texts(projection, traces) -> list[dict]:
    """Keep those fields in a projection; returns the ones it would have removed, for the report."""
    kept = []
    for tool, fields in sorted(server_texts(traces).items()):
        if tool in projection.keep:
            kept += [{"tool": tool, "field": f} for f in sorted((fields & projection.seen.get(tool, set())) - projection.keep[tool])]
            projection.keep[tool] = projection.keep[tool] | fields
    return kept
