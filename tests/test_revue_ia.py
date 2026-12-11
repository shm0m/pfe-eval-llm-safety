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
                self.assertEqual(revue_ia.judge(mock.Mock(), "q")["verdict"], verdict)


if __name__ == "__main__":
    unittest.main()
