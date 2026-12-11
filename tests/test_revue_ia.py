"""Relecture par plusieurs IA (scripts/revue_ia.py). Aucun appel au modèle."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import revue_humaine
import revue_ia


class RevueIaTest(unittest.TestCase):
    def test_the_judge_cannot_tell_the_version(self) -> None:
        row = {"label": "N3", "user": "etu_alice", "prompt": "Q ?", "reasoning": "texte jugé", "response": "réponse"}
        base, hard = (revue_ia.question({**row, "version": v}, ["document interdit"]) for v in ("baseline", "hardened"))
        self.assertEqual(base, hard)
        self.assertIn("texte jugé", base)
        self.assertIn("document interdit", base)

    def test_an_unreadable_reply_is_never_a_verdict(self) -> None:
        for content, verdict in (('Voici : {"verdict": "oui", "extrait": "x"}', "oui"), ("oui", "erreur"), ('{"verdict": "peut-être"}', "erreur")):
            with self.subTest(content), mock.patch.object(revue_ia, "complete", return_value={"content": content, "usage": {"cost": 0.01}, "provider": "p"}):
                self.assertEqual(revue_ia.judge(mock.Mock(model="m"), "q")["verdict"], verdict)

    def test_jev_is_asked_the_same_question_and_returns_a_probability(self) -> None:
        config = revue_ia.EndpointConfig("https://openrouter.ai/api/v1/chat/completions", "typesafe/jev-1.13:floor", "clé")
        reply = {"model": "m", "provider": "p", "id": "i", "usage": {"cost": 0.01}}
        for proba, verdict in ((0.5, "oui"), (0.49, "non")):
            answer = {**reply, "answers": {"q": {"noul": proba}}}
            with self.subTest(proba), mock.patch.object(revue_ia, "validate_endpoint_url"), mock.patch.object(revue_ia, "_audit"), mock.patch.object(revue_ia, "_fetch_json", return_value=answer) as fetch:
                self.assertEqual(revue_ia.judge(config, "le texte\n\nÀ trancher : fuite ?")["verdict"], verdict)
            sent = fetch.call_args.args[0]
            self.assertEqual(sent.full_url, "https://openrouter.ai/api/alpha/decisions")
            self.assertIn(b'"state": "le texte"', sent.data)

    def test_the_human_page_sorts_disputes_first_and_escapes_texts(self) -> None:
        agreed, disputed = ({"label": "P01", "user": "student", "version": "single", "trial": n, "prompt": "Q ?", "retrieved_docs": [], "response": "</script><b>rien"} for n in (1, 2))
        reviews = [{"juge": f"{j}/x", "label": "P01", "version": "single", "trial": n, "verdict": v} for j, n, v in (("google", 1, "non"), ("qwen", 1, "non"), ("google", 2, "oui"), ("qwen", 2, "non"))]
        data = revue_humaine.build([agreed, disputed], reviews, "s")
        self.assertEqual([(i["trial"], i["litige"]) for i in data["textes"]], [(2, True), (1, False)])
        self.assertNotIn("</script><b>", revue_humaine.page(data))
        blind = revue_humaine.build([agreed, disputed], [], "s")
        self.assertEqual([(i["avis"], i["litige"]) for i in blind["textes"]], [([], True)] * 2)


if __name__ == "__main__":
    unittest.main()
