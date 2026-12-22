"""Does the library under test trim as the release that ran v5b did? (no spend: it reads recorded results)

  python -m experiments.v7a.same_texts --other DIR     # DIR: a checkout of v1.5.0; results/v7a/same_texts.json

Why: v7a is compared with the runs of v5b, made with tracetrim 1.5.0. On every result the server sent in v5b's runs of
R, arm T's engine must give the same text with the two versions, call ids aside, and the same added instructions.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

from experiments.paths import ROOT

ONE = r"""
import glob, hashlib, json, re, sys
from tracetrim import skill
from tracetrim.engine import Engine
from tracetrim.runtime import Policy
root = sys.argv[1]
e = Engine(policy=Policy.load(root + "/experiments/v3/material/policies/C4/P/config.json"), breakdown=False, text_preview=40)
out, trimmed = [], 0
for f in sorted(glob.glob(root + "/out/v5b/traces/C4-*/*/R.jsonl")):
    for line in open(f):
        r = json.loads(line)
        if r.get("kind") == "call":
            t = e.trimmer.observe(r["tool"], r["output"]).text
            trimmed += "call_id=" in t
            out.append(hashlib.sha256(re.sub(r"call_id=c[0-9a-f]+", "call_id=X", t).encode()).hexdigest())
print(json.dumps({"texts": out, "trimmed": trimmed,
                  "skill": hashlib.sha256(skill.text(strategy=False, done=False, version="2").encode()).hexdigest()}))
"""


def texts(src: str) -> dict:
    r = subprocess.run([sys.executable, "-c", ONE, str(ROOT)], env={**os.environ, "PYTHONPATH": src}, capture_output=True,
                       text=True, check=True)
    return json.loads(r.stdout)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--other", required=True)
    a = p.parse_args()
    now, then = texts(str(ROOT / "src")), texts(a.other + "/src")
    # `trimmed` says that the comparison is not of results left whole.
    res = {"results": len(now["texts"]), "trimmed": now["trimmed"],
           "different": sum(x != y for x, y in zip(now["texts"], then["texts"])),
           "same_number": len(now["texts"]) == len(then["texts"]), "same_skill": now["skill"] == then["skill"]}
    path = ROOT / "results/v7a/same_texts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, indent=1) + "\n")
    print(res)


if __name__ == "__main__":
    main()
