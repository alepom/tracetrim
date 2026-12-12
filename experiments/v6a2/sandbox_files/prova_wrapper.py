#!/usr/bin/env python3
"""Try a wrapper on the raw outputs, as a developer tests a parser on sample responses.

  python3 strumenti/prova_wrapper.py W1/C4.json                      # check the file and the patterns
  python3 strumenti/prova_wrapper.py W1/C4.json dev/C4/A1            # every output of a run: leaves kept / removed
  python3 strumenti/prova_wrapper.py W1/C4.json dev/C4/A1/03-stripe_list_charges.output.txt --show
                                                                     # one output: what is kept, as JSON

The rules are those of FORMATO.md; this file applies them exactly as the comparison will. Standard library only.
"""
import json
import re
import sys
from pathlib import Path

FORMAT = "tracetrim-study/wrapper@1"
GONE = object()


def compile_pattern(pattern):
    core, below = (pattern[:-3], True) if pattern.endswith(".**") else (pattern, False)
    anywhere = core.startswith("**.")
    if anywhere:
        core = core[3:]
    if not core or "**" in core:
        raise ValueError(f"invalid pattern: {pattern!r}")
    return re.compile((r"^(?:.*\.)?" if anywhere else "^") + re.escape(core) + (r"(?:$|[.\[])" if below else "$"))


def leaves(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for v in node:
            yield from leaves(v, path + "[]")
    else:
        yield path, node


def project(node, keep, path=""):
    if isinstance(node, (dict, list)) and not node:
        return node                                  # empty to begin with: kept
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            r = project(v, keep, f"{path}.{k}" if path else k)
            if r is not GONE:
                out[k] = r
        return out or GONE
    if isinstance(node, list):
        out = [r for r in (project(v, keep, path + "[]") for v in node) if r is not GONE]
        return out or GONE
    return node if path in keep else GONE


def load(wrapper_file):
    spec = json.loads(Path(wrapper_file).read_text(encoding="utf-8"))
    assert spec.get("format") == FORMAT, f"format must be {FORMAT!r}"
    for key in ("case", "written_by", "sources", "why", "tools"):
        assert key in spec, f"missing key {key!r}"
    pats = {tool: [compile_pattern(p) for p in ps] for tool, ps in spec["tools"].items()}
    return spec, pats


def apply(pats, tool, text):
    try:
        payload = json.loads(text) if text else None
    except json.JSONDecodeError:
        payload = None
    if not isinstance(payload, (dict, list)):
        return text, None, None                      # not JSON: passes whole
    allp = [p for p, _ in leaves(payload)]
    if tool not in pats:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")), len(allp), len(allp)
    keep = {p for p in allp if any(rx.match(p) for rx in pats[tool])}
    r = project(payload, keep)
    r = ([] if isinstance(payload, list) else {}) if r is GONE else r
    return json.dumps(r, ensure_ascii=False, separators=(",", ":")), len(allp), len([p for p in allp if p in keep])


def tool_of(output_file):
    call = Path(str(output_file).replace(".output.txt", ".call.json"))
    return json.loads(call.read_text(encoding="utf-8"))["tool"]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    spec, pats = load(sys.argv[1])
    print(f"{sys.argv[1]}: format ok, {sum(len(v) for v in pats.values())} patterns for {len(pats)} tools")
    if len(sys.argv) < 3:
        return
    target = Path(sys.argv[2])
    files = sorted(target.glob("*.output.txt")) if target.is_dir() else [target]
    for f in files:
        tool = tool_of(f)
        text = f.read_text(encoding="utf-8")
        out, total, kept = apply(pats, tool, text)
        if total is None:
            print(f"  {f.name}: not JSON, passes whole ({len(text)} characters)")
        else:
            print(f"  {f.name}: leaves kept {kept}/{total}; characters {len(text)} -> {len(out)}")
        if "--show" in sys.argv:
            try:
                print(json.dumps(json.loads(out), indent=2, ensure_ascii=False))
            except json.JSONDecodeError:
                print(out)


if __name__ == "__main__":
    main()
