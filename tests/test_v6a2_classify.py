"""The classification of protocol v6a2 (experiments/v6a2/classify.py): the world it rebuilds is the one the billing
runs saw, it records what worlds.py sets, and the four classes follow the protocol's rules, in its order."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments.simulated.worlds import stripe_world  # noqa: E402
from experiments.v6a2 import classify as K  # noqa: E402


def test_the_rebuilt_world_is_the_world_of_the_runs():
    _, w = K.world()
    assert json.dumps(w, sort_keys=True) == json.dumps(stripe_world(), sort_keys=True)


def test_what_worlds_sets_is_recorded_and_what_the_generator_makes_is_not():
    explicit, w = K.world()
    failed = next(c for c in w["charges"] if c.get("outcome", {}) and c.get("failure_message"))
    e = explicit[failed["id"]]
    assert {"failure_message", "failure_code", "outcome.reason", "status", "payment_method_details.type"} <= e
    assert "payment_method_details.card.brand" not in e and "statement_descriptor_suffix" not in e
    refund = w["refunds"][0]
    assert explicit[refund["id"]] >= {"reason", "status", "amount"} and "pending_reason" not in explicit[refund["id"]]
    assert "number" in explicit[w["invoices"][0]["id"]]                # assigned after make


def test_the_classes_follow_the_protocol_in_its_order():
    explicit, w = K.world()
    cus = w["customers"][0]
    leaves = {rel: (v, owner) for _, v, owner, rel in K.walk(cus)}
    assert K.classify(cus["id"], cus["id"], "id") == "identifier"
    assert K.classify("customer", cus["id"], "object") == "type tag"
    assert K.classify(cus["email"], cus["id"], "email") == "scenario fact"
    assert K.classify(leaves["phone"][0], cus["id"], "phone") == "generated"
    charge = w["charges"][0]
    # a reference to another object of the world is an identifier, even where worlds.py set it
    assert K.classify(charge["customer"], charge["id"], "customer") == "identifier"


def test_every_identifier_of_the_world_is_known():
    _, w = K.world()
    assert not K.unknown_ids(w)
    assert K.unknown_ids({"id": "ch_ABCDEFGHIJKLMN"}) == {"ch_ABCDEFGHIJKLMN"}
