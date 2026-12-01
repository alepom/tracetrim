"""How `langchain-google-genai` passes a tool result to Gemini, for the three forms of Study 5 (no spend: its
converter is run offline, no model is called).

  <python with langchain-google-genai> -m experiments.v5.langchain_format    # results/v5c/langchain_format.json

Why: the study's adapter (experiments/gemini.py) sends a tool result that parses as a JSON object as a structured
function response and any other text as a string, and a trimmed result with its notice line is no longer JSON. This
checks that the LangChain integration does the same, by running its own converter (`_parse_chat_history`) on a
complete object, a trimmed object followed by its line, and one with the notice inside it (`notice="json"`). The
package is not a dependency of the study: run it with an environment that has it.
"""
from __future__ import annotations

import argparse
import inspect
import json
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORMS = {
    "complete_object": '{"data":[{"id":"in_1","amount_due":100}]}',
    "trimmed_with_line": '{"data":[{"id":"in_1","amount_due":100}]}\n[trimmed] call_id=c1 hidden: data[].lines',
    "notice_inside": '{"data":[{"id":"in_1","amount_due":100}],"[trimmed]":{"call_id":"c1","hidden":["data[].lines"]}}',
}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "results/v5c/langchain_format.json")
    a = p.parse_args(argv)
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from langchain_google_genai import chat_models
    parse = chat_models._parse_chat_history
    kwargs = {"convert_system_message_to_human": False} if "convert_system_message_to_human" in inspect.signature(parse).parameters else {}
    res = {"package": "langchain-google-genai", "version": version("langchain-google-genai"),
           "langchain-core": version("langchain-core"), "converter": "_parse_chat_history", "forms": {}}
    for form, content in FORMS.items():
        msgs = [HumanMessage("x"), AIMessage("", tool_calls=[{"name": "t", "args": {}, "id": "c1"}]),
                ToolMessage(content, tool_call_id="c1", name="t")]
        out = parse(msgs, **kwargs)
        contents = out[1] if isinstance(out, tuple) else out
        fr = next(part.function_response for c in contents for part in (c.parts or []) if part.function_response)
        r = dict(fr.response)
        res["forms"][form] = {"sent_as": "string under 'output'" if list(r) == ["output"] and isinstance(r["output"], str)
                              else "structured object", "keys": list(r)}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2) + "\n")
    for form, v in res["forms"].items():
        print(f"{form:18} -> {v['sent_as']}  {v['keys']}")
    print(f"{res['package']} {res['version']}; written {a.out}")


if __name__ == "__main__":
    main()
