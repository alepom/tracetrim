"""Studio 5, Fase 0 (nessuna spesa): le esecuzioni di gemini-3.8-flash della Parte D (protocollo v3d), rigiocate in
modalità automatica invece che con la proiezione congelata.

Domanda: con le regole della 1.5 (AutoTrim, min_runs=5, apprendimento continuo, spegnimento di un tool quando
l'agente ne espande almeno la metà dei risultati ridotti su almeno 4), tracetrim avrebbe smesso di tagliare i tool
che Gemini recuperava sempre, e dopo quante esecuzioni?

Come: le prime esecuzioni R (output completi) nell'ordine del calendario v3d fanno da apprendimento; poi le 36
esecuzioni P2 (skill 2, il default della 1.4 e della 1.5), nell'ordine del calendario. Ogni chiamata passa da
tt.output(); ogni `expand` registrato si ripete con il call_id nuovo, ma solo se nel rigioco quella chiamata è stata
davvero ridotta; la risposta finale chiude l'esecuzione con tt.done().

Limite (da dichiarare): è un rigioco controfattuale. Il modello ha visto la proiezione congelata, non quella appresa
qui: se la proiezione appresa nasconde campi diversi, il modello vero avrebbe chiesto cose diverse. Il rigioco dice
se e quando lo spegnimento scatterebbe con quel comportamento di recupero, non quanto costerebbe davvero.

Uso:  python -m experiments.v5.phase0_replay [--learn N] [--out results/v5/phase0.json]
"""
import argparse
import json
import re
import tempfile
from pathlib import Path

from tracetrim.auto import AutoTrim
from tracetrim.evidence import Adaptive

ROOT = Path(__file__).resolve().parents[2]
TRACES = ROOT / "out" / "v3d" / "traces"
SCHEDULE = ROOT / "experiments" / "v3d" / "material" / "schedule.json"
CALL_ID = re.compile(r"call_id=(c[0-9a-f]+)")


def read(slot: str) -> list[dict]:
    task, rep, arm = slot.split("/")
    return [json.loads(line) for line in (TRACES / task / rep / f"{arm}.jsonl").open()]


def answer_of(rows: list[dict]) -> str:
    # nel formato v3 i prompt hanno kind «system» e «prompt»; la risposta finale è l'unica riga «message»
    messages = [r for r in rows if r.get("kind") == "message"]
    return messages[-1]["text"] if messages else ""


def args_of(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    return value or {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--learn", type=int, default=6, help="esecuzioni R di apprendimento (default 6: min_runs=5 + 1)")
    ap.add_argument("--out", default=str(ROOT / "results" / "v5" / "phase0.json"))
    ap.add_argument("--promote", action="store_true", help="promozione dei campi attiva (spenta di default nella 1.5)")
    a = ap.parse_args()
    schedule = json.loads(SCHEDULE.read_text())
    learn = [s for s in schedule if s.endswith("/R")][: a.learn]
    trimmed = [s for s in schedule if s.endswith("/P2")]
    work = Path(tempfile.mkdtemp(prefix="v5-phase0-"))
    tt = AutoTrim(work, min_runs=5, adaptive=Adaptive(promote=True) if a.promote else None)
    log = []
    checks = {"calls": 0, "expand_recorded": 0, "expand_replayed": 0, "expand_skipped_not_trimmed": 0}
    for i, slot in enumerate(learn + trimmed):
        rows = read(slot)
        ids = {}
        served = raw = 0
        trimmed_calls = expands = 0
        for r in rows:
            if r.get("kind") != "call":
                continue
            if r["tool"] == "expand":
                checks["expand_recorded"] += 1
                req = args_of(r.get("arguments"))
                new = ids.get(req.get("call_id"))
                if new is None:
                    checks["expand_skipped_not_trimmed"] += 1
                    continue
                tt.expand({"call_id": new, "fields": req.get("fields", [])})
                checks["expand_replayed"] += 1
                expands += 1
                continue
            checks["calls"] += 1
            out = tt.output(r["tool"], args_of(r.get("arguments")), r["output"])
            raw += len(r["output"])
            served += len(out)
            old = CALL_ID.search(r.get("sent") or "")
            new = CALL_ID.search(out)
            if new:
                trimmed_calls += 1
                if old:
                    ids[old.group(1)] = new.group(1)
        tt.done(answer_of(rows))
        off = sorted(tt.learner.state.get("off", {}))
        log.append({"n": i + 1, "slot": slot, "phase": "learn" if slot in learn else "P2", "trimmed_calls": trimmed_calls,
                    "expands_replayed": expands, "served_chars_share": round(served / raw, 3) if raw else None,
                    "tools_off": off})
    state = tt.learner.state
    per_tool = {t: {"trimmed": state["trimmed"].get(t, 0), "expanded": state["expanded"].get(t, 0),
                    "expand_runs": len(state.get("expand_runs", {}).get(t, []))} for t in sorted(state["trimmed"])}
    config = json.loads((work / "report.config.json").read_text())
    promoted = config.get("auto", {}).get("promoted", {})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"learn_runs": a.learn, "promote": a.promote, "checks": checks,
                                       "per_tool": per_tool, "promoted": promoted, "runs": log}, indent=1) + "\n")
    print("per tool:", json.dumps(per_tool))
    print("campi promossi:", json.dumps(promoted))
    print(json.dumps(checks))
    print(f"{'n':>3}  {'esecuzione':16} {'fase':5} {'ridotte':>7} {'expand':>6} {'quota':>6}  tool spenti")
    for e in log:
        print(f"{e['n']:>3}  {e['slot']:16} {e['phase']:5} {e['trimmed_calls']:>7} {e['expands_replayed']:>6} "
              f"{e['served_chars_share'] if e['served_chars_share'] is not None else '-':>6}  {', '.join(e['tools_off']) or '-'}")


if __name__ == "__main__":
    main()
