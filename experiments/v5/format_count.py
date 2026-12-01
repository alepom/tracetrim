"""How many tokens Gemini counts for the same tool results, written in different ways (no spend: Vertex AI's
count_tokens is free).

  python -m experiments.v5.format_count                 # every run of arm T of protocol v5b
  python -m experiments.v5.format_count --runs 2        # the first two, to try it

Why: in protocol v5b the trimmed arm sent 35% less text than complete outputs, yet Gemini counted more input tokens.
The adapter (experiments/gemini.py, as langchain-google-genai and langchain-google-vertexai do) passes a result that
parses as a JSON object as a structured object, and anything else as an escaped string: a trimmed result, followed by
its `[trimmed]` line, is no longer JSON and goes the expensive way. This script counts, run by run, the ordinary
results (not `expand`) of arm T in each form:

  full_object      the original output, compact, as an object (what the arm without tracetrim sends for them)
  trimmed_string   what arm T sent: body and `[trimmed]` line, as {"output": text}
  body_object      the trimmed body alone, as an object (a lower bound: no notice at all)
  notice_string    the notice inside the object, as a string under the key "[trimmed]"
  notice_object    the notice inside the object, as {"call_id": ..., "hidden": [...]}
  notice_grouped   the same, with the hidden fields grouped by their common path: {"data[]": ["balance", ...]}
  full_string      the original output, compact, as {"output": text} (what text-only integrations send)

The free count does not weigh the two forms as billing does: experiments/v5/count_calibration.py found that a counted
token of results bills about 1.09 tokens sent as an object and 0.97 sent as a string, so the cost of the string form
is smaller than counted here (docs/measures-v5.md).

A result that was not trimmed is counted the same in every form but the two «string» ones. Results that are not JSON
objects (lists, errors) cannot hold a key and keep their line: they are counted as the adapter sends them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.gemini import function_response_payload, vertex_client
from experiments.paths import ROOT

MARK = "\n[trimmed] "
KEY = "[trimmed]"
MODEL = "gemini-3.8-flash"
FORMS = ("full_object", "trimmed_string", "body_object", "notice_string", "notice_object", "notice_grouped",
         "full_string")
INSIDE = ("body_object", "notice_string", "notice_object", "notice_grouped")


def compact(text: str) -> str:
    try:
        return json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))
    except ValueError:
        return text


def notice_fields(annotation: str) -> dict:
    """'call_id=c… hidden: a, b (2 fields), …' -> {"call_id": "c…", "hidden": ["a", "b (2 fields)", …]}.
    The previews (1.5) stay one string: they are not groups."""
    head, _, hidden = annotation.partition(" hidden: ")
    hidden, sep, previews = hidden.partition(" · text, first characters: ")
    out = {"call_id": head.removeprefix("call_id="), "hidden": hidden.split(", ") if hidden else []}
    if sep:
        out["text_preview"] = previews
    return out


def grouped(fields: dict) -> dict:
    """The hidden fields by the path they share: "data[].balance" -> {"data[]": ["balance"]}; a top-level field
    under ".". A shorter notice, for counting: expand would need the full paths back."""
    groups: dict[str, list[str]] = {}
    for h in fields["hidden"]:
        name, _, note = h.partition(" (")
        head, dot, last = name.rpartition(".")
        groups.setdefault(head if dot else ".", []).append(last + (" (" + note if note else ""))
    return {**fields, "hidden": groups}


def forms(row: dict) -> dict[str, dict]:
    """The function-response payload of one call in each form."""
    raw, sent = row["output"], row.get("sent") or row["output"]
    full = function_response_payload(compact(raw))
    out = {"full_object": full, "full_string": {"output": compact(raw)},
           "trimmed_string": function_response_payload(sent)}
    if MARK not in sent:
        for f in INSIDE:
            out[f] = function_response_payload(sent)
        return out
    body, annotation = sent.rsplit(MARK, 1)
    data = json.loads(body)
    if not isinstance(data, dict) or KEY in data:
        for f in INSIDE:
            out[f] = out["trimmed_string"]
        return out
    out["body_object"] = data
    out["notice_string"] = {**data, KEY: annotation}
    out["notice_object"] = {**data, KEY: notice_fields(annotation)}
    out["notice_grouped"] = {**data, KEY: grouped(notice_fields(annotation))}
    return out


def count(client, parts: list) -> int:
    from google.genai import types
    contents = [types.Content(role="user", parts=parts)]
    return client.models.count_tokens(model=MODEL, contents=contents).total_tokens


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--traces", type=Path, default=ROOT / "out/v5b/traces")
    p.add_argument("--arm", default="T")
    p.add_argument("--runs", type=int, default=0, help="only the first N runs (0: all)")
    p.add_argument("--out", type=Path, default=ROOT / "out/v5b/format_count.json")
    a = p.parse_args(argv)
    from google.genai import types
    client = vertex_client()
    paths = sorted(a.traces.glob(f"*/*/{a.arm}.jsonl"))
    if a.runs:
        paths = paths[:a.runs]
    totals = {f: 0 for f in FORMS}
    calls = trimmed = objects = 0
    per_run = []
    for path in paths:
        rows = [json.loads(line) for line in path.open()]
        rows = [r for r in rows if r.get("kind") == "call" and r.get("tool") != "expand" and r.get("output") is not None]
        payloads = [forms(r) for r in rows]
        calls += len(rows)
        trimmed += sum(MARK in (r.get("sent") or "") for r in rows)
        objects += sum(MARK in (r.get("sent") or "") and "call_id" in json.dumps(pl["notice_object"]) for r, pl in zip(rows, payloads))
        run = {"run": f"{path.parent.parent.name}/{path.parent.name}"}
        for f in FORMS:
            parts = [types.Part.from_function_response(name=r["tool"], response=pl[f]) for r, pl in zip(rows, payloads)]
            run[f] = count(client, parts) if parts else 0
            totals[f] += run[f]
        per_run.append(run)
        print(run["run"], *(run[f] for f in FORMS), flush=True)
    res = {"model": MODEL, "arm": a.arm, "runs": len(paths), "calls": calls, "trimmed_calls": trimmed,
           "trimmed_json_objects": objects, "totals": totals, "per_run": per_run}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    base = totals["full_object"] or 1
    print(f"\n{a.arm}: {len(paths)} runs, {calls} calls, {trimmed} trimmed ({objects} JSON objects)")
    print(f"{'form':16} {'tokens':>9} {'vs full_object':>15}")
    for f in FORMS:
        print(f"{f:16} {totals[f]:>9,} {totals[f] / base - 1:>+14.1%}")
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
