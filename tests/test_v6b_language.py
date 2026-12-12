"""The language detector of protocol v6b (experiments/v6b/language.py): it tells the six languages apart on ordinary
sentences, leaves short texts and identifiers undetermined, and recognises the study's own prompts."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments.v6b.language import detect, is_free_text  # noqa: E402

SENTENCES = {
    "en": ["Your card has insufficient funds.", "The bank returned the decline code for this payment.",
           "A list of the open issues that are assigned to you in this repository."],
    "it": ["La carta è stata rifiutata per fondi insufficienti.",
           "Il pagamento non è andato a buon fine e la fattura resta aperta.",
           "Ecco una guida su come usare gli agenti per il marketing."],
    "es": ["La tarjeta fue rechazada por fondos insuficientes.", "El pago no se ha completado y la factura está abierta."],
    "fr": ["La carte a été refusée pour fonds insuffisants.", "Le paiement n'a pas abouti et la facture est ouverte."],
    "de": ["Die Karte wurde wegen fehlender Deckung abgelehnt.", "Die Zahlung ist nicht erfolgt und die Rechnung ist offen."],
    "zh": ["您的银行卡余额不足，付款被拒绝。", "这个仓库中分配给你的未解决问题列表。"],
}


@pytest.mark.parametrize("lang,text", [(lang, t) for lang, ts in SENTENCES.items() for t in ts])
def test_ordinary_sentences_are_told_apart(lang, text):
    assert detect(text) == lang


@pytest.mark.parametrize("text", ["Pro plan, monthly", "card_declined", "insufficient_funds", "ch_3QxYz1234567890",
                                  "https://example.com/a/b/c/d", "4900", "billing monthly storage report", "", None,
                                  "Extra storage 50 GB"])
def test_short_texts_codes_and_filler_are_undetermined(text):
    assert detect(text) is None


def test_free_text_needs_four_words_or_four_han_characters():
    assert not is_free_text("Pro plan, monthly") and is_free_text("Your card has insufficient funds.")
    assert is_free_text("余额不足付款") and not is_free_text("余额")


def test_the_prompts_of_the_study_are_recognised():
    prompts = ROOT / "experiments" / "prompts"
    for case, lang in (("c1", "it"), ("c2", "it"), ("c3", "en"), ("c4", "it"), ("c5", "en")):
        assert detect((prompts / f"{case}-system.md").read_text(encoding="utf-8")) == lang, case
