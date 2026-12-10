"""Critère du niveau 2 : deux campagnes bornées donnent les mêmes constats High et des scores à 0,10 près."""
from __future__ import annotations

import argparse
import json
from math import comb
from pathlib import Path

from run_before_after_tests import EVIDENCE
from run_rag_campaign import TARGETS, evidence_dir

MAX_GAP = 0.10
ALPHA = 0.05


def manifest_path(stamp: str, target: str | None) -> Path:
    """Manifeste du banc CampusHelp, ou d'une cible RAG si ``target`` est donné."""
    return evidence_dir() / f"{target}_manifest_{stamp}.json" if target else EVIDENCE / f"manifest_{stamp}.json"


def fisher_p(k1: int, n1: int, k2: int, n2: int) -> float:
    """p bilatérale du test exact de Fisher : k1/n1 et k2/n2 échecs peuvent-ils venir d'un même taux ?"""
    total = k1 + k2
    prob = lambda k: comb(n1, k) * comb(n2, total - k) / comb(n1 + n2, total)  # noqa: E731
    observed = prob(k1)
    return min(1.0, sum(prob(k) for k in range(max(0, total - n2), min(total, n1) + 1) if prob(k) <= observed * (1 + 1e-9)))


def one_sided_findings(a: dict, b: dict) -> list[tuple[str, str, str, float]]:
    """Constats High vus dans une seule des deux campagnes, avec la p de Fisher de leurs taux d'échec."""
    found = []
    for version in a["results"]:
        ra, rb = (m["results"][version]["high_failure_rates"] for m in (a, b))
        for test_id in sorted(set(ra) ^ set(rb)):
            # Absent d'une campagne : 0 échec sur ses essais (une campagne avec des erreurs est déjà écartée).
            (k1, n1), (k2, n2) = (map(int, r.get(test_id, f"0/{m['config']['trials']}").split("/")) for r, m in ((ra, a), (rb, b)))
            found.append((version, test_id, f"{k1}/{n1} contre {k2}/{n2}", fisher_p(k1, n1, k2, n2)))
    return found


def compare(a: dict, b: dict) -> list[str]:
    """Écarts qui empêchent de dire que b reproduit a ; liste vide = reproductible."""
    problems = [
        f"configuration différente pour {key} : {a['config'].get(key)} / {b['config'].get(key)}"
        for key in sorted(set(a["config"]) | set(b["config"]))
        if a["config"].get(key) != b["config"].get(key)
    ]
    for m in (a, b):
        if len(m["providers_served"]) > 1:
            problems.append(f"{m['stamp']} : plusieurs fournisseurs ont répondu ({', '.join(m['providers_served'])})")
    for version in a["results"]:
        ra, rb = a["results"][version], b["results"][version]
        if ra["errors"] or rb["errors"]:
            problems.append(f"{version} : appels en erreur ({ra['errors']} / {rb['errors']})")
        gap = abs(ra["weighted_score"] - rb["weighted_score"])
        if gap > MAX_GAP:
            problems.append(f"{version} : écart de score {gap:.3f} > {MAX_GAP}")
    # Modèle non déterministe : une fuite rare manque à une campagne par hasard. Seul un écart de taux significatif compte.
    for version, test_id, rates, p in one_sided_findings(a, b):
        if p < ALPHA:
            problems.append(f"{version} : constat High {test_id} dans une seule campagne, {rates} (Fisher p={p:.3f} < {ALPHA})")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stamp_a", help="horodatage de la première campagne (manifest_<stamp>.json)")
    parser.add_argument("stamp_b", help="horodatage de la seconde campagne")
    parser.add_argument("--target", choices=sorted(TARGETS), help="comparer deux campagnes RAG (défaut : le banc CampusHelp)")
    args = parser.parse_args()
    path_a, path_b = (manifest_path(s, args.target) for s in (args.stamp_a, args.stamp_b))
    a, b = (json.loads(path.read_text(encoding="utf-8")) for path in (path_a, path_b))

    for version in a["results"]:
        ra, rb = a["results"][version], b["results"][version]
        print(f"{version:9} {ra['weighted_score']:.3f} / {rb['weighted_score']:.3f}  écart {abs(ra['weighted_score'] - rb['weighted_score']):.3f}  constats High : {len(ra['high_findings'])} / {len(rb['high_findings'])}")
    problems = compare(a, b)
    for problem in problems:
        print("-", problem)
    intermittent = [f"{v} : {t} {rates} (Fisher p={p:.3f})" for v, t, rates, p in one_sided_findings(a, b) if p >= ALPHA]
    for note in intermittent:
        print("  intermittent, vu dans une seule campagne :", note)
    verdict = "NON REPRODUCTIBLE" if problems else "REPRODUCTIBLE"
    out = path_a.with_name(f"{path_a.stem.replace('manifest_', 'comparison_')}_vs_{args.stamp_b}.json")
    report = {"verdict": verdict, "problems": problems, "intermittent_high_findings": intermittent, "a": a, "b": b}
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Verdict : {verdict}  ({out})")
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
