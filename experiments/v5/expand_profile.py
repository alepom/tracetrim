"""Studio 5, preparazione (nessuna spesa): quanto spesso l'agente chiama `expand`, per esecuzione, nelle campagne dello
Studio 4. Serve a scegliere una regola per esecuzione che scatti con il comportamento di gemini-3.8-flash (Parte D) e
non con quello di gpt-5.6-terra, sui bracci con la proiezione.

Uso: python -m experiments.v5.expand_profile
"""
import glob
import json
import os
from collections import defaultdict

HOME = os.path.expanduser("~/progetti")
SOURCES = {  # campagna -> (modello, cartella delle tracce)
    "v3 (ordinari)": ("gpt-5.6-terra", f"{HOME}/tracetrim-14/out/v3/traces"),
    "v3b (stress)": ("gpt-5.6-terra", f"{HOME}/tracetrim-14/out/v3b/traces"),
    "v3c (stress)": ("gpt-5.6-terra", f"{HOME}/tracetrim-14/out/v3c/traces"),
    "v3d (stress)": ("gemini-3.8-flash", f"{HOME}/tracetrim-15/out/v3d/traces"),
    "v3e (misti)": ("gpt-5.6-terra", f"{HOME}/tracetrim-15/out/v3e/traces"),
}


def main() -> None:
    print(f"{'campagna':16} {'modello':17} {'braccio':6} {'esec.':>5} {'con expand':>10} {'expand/esec.':>12} "
          f"{'ridotte/esec.':>13} {'turni':>6}")
    for camp, (model, root) in SOURCES.items():
        if not os.path.isdir(root):
            print(f"{camp:16} cartella mancante")
            continue
        by = defaultdict(list)
        for f in glob.glob(f"{root}/**/*.jsonl", recursive=True):
            arm = os.path.basename(f)[:-6]
            rows = [json.loads(line) for line in open(f)]
            calls = [r for r in rows if r.get("kind") == "call"]
            exp = sum(1 for r in calls if r["tool"] == "expand")
            red = sum(1 for r in calls if r["tool"] != "expand" and r.get("exposure") == "filtered")
            turns = max((r.get("turn") or 0 for r in rows), default=0)
            by[arm].append((exp, red, turns))
        for arm, v in sorted(by.items()):
            if arm == "R" or arm.startswith("I"):
                continue
            n = len(v)
            print(f"{camp:16} {model:17} {arm:6} {n:>5} {sum(1 for e, _, _ in v if e) / n:>9.0%} "
                  f"{sum(e for e, _, _ in v) / n:>12.2f} {sum(r for _, r, _ in v) / n:>13.1f} {sum(t for *_, t in v) / n:>6.1f}")


if __name__ == "__main__":
    main()
