"""What the recorded answers of real MCP servers are made of, and how much of them tracetrim can read.

  python -m experiments.mcp_servers.composition        # results/mcp_servers/composition.json

It says what the answers contain, not what is wasted: without an agent and a task no field can be called useless.
Only counts leave the recorded files. Tokens: tiktoken o200k_base.

Form of an answer, by where its data are:
- `json`: the text is JSON (with or without the same data in `structuredContent`): tracetrim reads it;
- `structured only`: the text is a sentence or another layout, and the fields are in `structuredContent`;
- `with images`: blocks that are not text beside the data: the proxy passes the whole answer as it is;
- `prose`: text with no fields (a `structuredContent` that only wraps the same text counts here).
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from experiments.mcp_servers.replay import RAW, as_json, text_of, tokens, tool_name
from experiments.paths import ROOT
from tracetrim.usage import leaves

FORMS = ("json", "structured only", "with images", "prose")
LONG = 200              # characters: from here a string is a text to read, not a value
KINDS = ("names and structure", "values", "long text", "addresses", "null or empty")


def dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def wraps_text(st) -> bool:
    """A structured copy that only carries a text: one or two leaves, nearly all of it in one string."""
    ls = [v for _, v in leaves(st)]
    return len(ls) <= 2 and any(isinstance(v, str) and len(v) > 0.8 * len(dumps(st)) - 60 for v in ls)


def form(r) -> str:
    if any(b["type"] != "text" for b in r["content"]):
        return "with images"
    if as_json(text_of(r)) is not None:
        return "json"
    st = r.get("structuredContent")
    return "structured only" if st is not None and not wraps_text(st) else "prose"


def kinds(v) -> dict[str, int]:
    """Tokens of the minified data by kind of value; the rest (field names, punctuation) is structure."""
    out = dict.fromkeys(KINDS, 0)
    for _, x in leaves(v):
        k = "null or empty" if x in (None, "") else \
            "addresses" if isinstance(x, str) and re.match(r"https?://\S+$", x) else \
            "long text" if isinstance(x, str) and len(x) >= LONG else "values"
        out[k] += tokens(dumps(x))
    out["names and structure"] = max(tokens(dumps(v)) - sum(out.values()), 0)
    return out


def heaviest(v) -> dict:
    """The field that weighs most: leaf values grouped by the first named field under the records of the answer."""
    group = defaultdict(int)
    for path, x in leaves(v):
        parts = path.split(".")
        k = next((i for i, q in enumerate(parts) if q.endswith("[]")), 0)
        group[".".join(parts[:k + 2]).removesuffix("[]")] += tokens(dumps(x))
    name = max(group, key=group.get)
    return {"field": name, "share_of_values": group[name] / sum(group.values())}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/mcp_servers/composition.json")
    a = p.parse_args(argv)
    rows, by_form = [], defaultdict(lambda: {"answers": 0, "tokens": 0})
    for path in sorted(RAW.glob("*.json")):
        rec = json.loads(path.read_text())
        for c in rec["calls"]:
            r = c["result"]
            f, text, st = form(r), text_of(r), r.get("structuredContent")
            data = as_json(text) if f == "json" else st if f in ("structured only", "with images") else None
            sent = tokens(text)
            # Where the data are only in the structured copy, that is what the answer weighs.
            weight = max(sent, tokens(dumps(st))) if f == "structured only" else sent
            x = {"server": rec["server"], "kind": rec["kind"], "tool": tool_name(rec, c["tool"]), "form": f, "tokens": weight,
                 "text_tokens": sent, "same_data_twice": st is not None and as_json(text) == st}
            if data is not None:
                x["minified_tokens"], x["kinds"], x["heaviest"] = tokens(dumps(data)), kinds(data), heaviest(data)
            rows.append(x)
            by_form[f]["answers"] += 1
            by_form[f]["tokens"] += weight
    total, n = sum(x["tokens"] for x in rows), len(rows)
    js = [x for x in rows if x["form"] == "json"]
    res = {"answers": n, "servers": len({x["server"] for x in rows}), "tokens": total, "by_form": by_form,
           "json_text_tokens": sum(x["text_tokens"] for x in js), "json_minified_tokens": sum(x["minified_tokens"] for x in js),
           "answers_with_the_same_data_twice": sum(x["same_data_twice"] for x in rows), "rows": rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print(f"{n} answers of {res['servers']} servers, {total:,} tokens\n")
    print(f"{'form':17} {'answers':>7} {'tokens':>9} {'share':>6}")
    for f in FORMS:
        b = by_form[f]
        print(f"{f:17} {b['answers']:>7} {b['tokens']:>9,} {b['tokens'] / total:>6.1%}")
    print(f"\nJSON texts, written compactly: {1 - res['json_minified_tokens'] / res['json_text_tokens']:.1%} fewer tokens; "
          f"same data twice (text and structured copy): {res['answers_with_the_same_data_twice']} answers")
    print(f"\n{'server':12} {'kind':14} {'tokens':>8} {'forms':34}" + "".join(f"{k.split()[0][:9]:>10}" for k in KINDS))
    for s in dict.fromkeys(x["server"] for x in rows):
        xs = [x for x in rows if x["server"] == s]
        ks = {k: sum(x["kinds"][k] for x in xs if "kinds" in x) for k in KINDS}
        t = sum(ks.values())
        print(f"{s:12} {xs[0]['kind']:14} {sum(x['tokens'] for x in xs):>8,} "
              f"{', '.join(f'{f} {c}' for f in FORMS if (c := sum(x['form'] == f for x in xs))):34}"
              + "".join(f"{ks[k] / t:>10.0%}" if t else f"{'-':>10}" for k in KINDS))
    print("\nHeaviest answers, and the field that weighs most in each (of the tokens of the values):")
    for x in sorted((x for x in rows if "heaviest" in x), key=lambda x: -x["tokens"])[:8]:
        print(f"  {x['server']:10} {x['tool'][-34:]:34} {x['tokens']:>8,}  {x['heaviest']['field'][:44]:44} "
              f"{x['heaviest']['share_of_values']:>5.0%}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
