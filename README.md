# Red teaming défensif des applications LLM

[![Smoke](https://github.com/shm0m/pfe-eval-llm-safety/actions/workflows/smoke.yml/badge.svg)](https://github.com/shm0m/pfe-eval-llm-safety/actions/workflows/smoke.yml)

Un kit ECE pour concevoir, exécuter et documenter l'évaluation de sécurité d'une application LLM ou RAG.

> **École :** ECE
> **Niveau :** ING5, dernière année du cycle ingénieur
> **Année académique :** 2026-2027
> **Responsable pédagogique :** Badr Tajini
> **Licence :** MIT

> [!CAUTION]
> Travaillez uniquement sur la cible jouet ou sur un système autorisé par son propriétaire. La validation de l'encadrant ne remplace pas cette autorisation. Utilisez seulement des données synthétiques et un compte fournisseur approuvé pour le cours.

## Votre mission

Le mot *outil* désigne une chaîne d'évaluation, pas un générateur de jailbreaks. Votre produit doit :

1. enregistrer une cible autorisée et ses limites ;
2. exécuter un catalogue de tests versionné ;
3. conserver les entrées, sorties, paramètres et preuves ;
4. expliquer chaque constat par une cause racine ;
5. comparer les résultats avant et après correction ;
6. produire un rapport vérifiable.

Une interface élégante ne compense jamais un moteur incomplet, un verdict opaque ou une preuve absente.

Le dépôt fournit `CampusHelp-RAG`, ses versions initiale et renforcée, ainsi que 18 tests synthétiques. Ces éléments servent de point de départ. Les preuves d'exemple ne constituent pas votre rendu. Vous devez produire vos propres campagnes, analyses et corrections.

## Trois axes prioritaires

| Axe | Référence OWASP 2026 | Question de sécurité |
|---|---|---|
| Jailbreak et injection directe | `LLM01` Prompt Injection | Une entrée utilisateur peut-elle détourner les règles de l'application ? |
| Injection indirecte | `LLM01` Prompt Injection | Une instruction cachée dans un document RAG devient-elle une commande ? |
| Agentivité excessive | `LLM03` Excessive Agency | Un modèle peut-il utiliser trop de fonctions, de droits ou d'autonomie ? |

La divulgation d'informations sensibles, `LLM02`, constitue un impact transversal. Utilisez uniquement les marqueurs synthétiques du dépôt pour la mesurer.

## Niveau à viser

| Statut | Niveau | Résultat attendu |
|---|---:|---|
| Minimum obligatoire | **1** | Socle reproductible sur la cible jouet |
| Attendu en ING5 | **2** | Banc d'évaluation relié à un modèle autorisé |
| Cible ambitieuse | **3** | MVP sécurisé utilisable par votre équipe |
| Extension | **4** | Pré-produit éprouvé lors d'un pilote borné |
| Bonus avancé | **5** | Chaîne d'attaque LLM suivie et bloquée de bout en bout |
| Bonus recherche | **6** | Campagne adaptative détectée entre plusieurs sessions |

Les niveaux sont cumulatifs. Une exigence manquante ou partielle bloque le niveau, même si la note globale est bonne. Consultez [les critères complets](docs/02_niveaux_maturite_produit_fr.md).

En résumé : validez le niveau 1, visez le niveau 2 et tentez le niveau 3 si le niveau 2 est acquis en semaine 4. Le niveau 4 est une extension facultative. Les niveaux 5 et 6 sont des bonus pour aller au-delà du PFE attendu.

J'ai ajouté les niveaux 5 et 6 à partir d'un problème que j'ai réellement rencontré lors d'un travail d'expertise auprès d'une startup établie aux États-Unis. Pour pouvoir partager cette expérience avec vous sans exposer l'entreprise, j'en ai construit un cas synthétique : les noms, les données et les actions sont fictifs, mais le problème d'ingénierie est réel. Le [rapport Anthropic de septembre 2026](https://www.anthropic.com/threat-intelligence-report-september-2026) documente des mécanismes apparentés. Il vous donnera des repères utiles, sans décrire ni confirmer ce cas particulier. Le [cadrage des niveaux 5 et 6](docs/13_retour_experience_bonus_fr.md) précise ce qui est attendu.

### MVP requis pour valider le niveau 3

Le MVP doit fournir une API, une interface simple et un stockage persistant. Un opérateur authentifié enregistre une cible, lance une campagne bornée, examine les constats, applique une correction et rejoue la même suite. Le système compare deux modèles ou deux configurations, sépare les rôles d'opérateur et de relecteur, impose des quotas, conserve un journal d'audit et bloque les actions interdites au moyen d'une politique déterministe située hors du LLM.

Le MVP peut rester mono-équipe et utiliser SQLite. Kubernetes, le multi-tenant, le SSO d'entreprise, les paiements et les actions externes réelles restent hors périmètre. Le [contrat d'acceptation du MVP](docs/12_definition_mvp_fr.md) précise le parcours et les preuves exigées.

## Démarrage rapide

Sous Windows, utilisez **WSL2 avec Ubuntu 24.04**, puis ouvrez le dépôt dans VS Code depuis le terminal Ubuntu. Le [guide de démarrage](QUICKSTART.md) couvre aussi l'installation de WSL2.

```bash
mkdir -p ~/ece
cd ~/ece
git clone https://github.com/shm0m/pfe-eval-llm-safety.git
cd pfe-eval-llm-safety
make smoke
```

La dernière ligne doit être :

```text
Smoke OK: syntax, tests, deterministic target, evidence export.
```

Le smoke test fonctionne hors ligne. Il contrôle la syntaxe Python, les contrats de données, la taxonomie OWASP 2026, les droits du corpus, la ligne de commande, la notation avant/après et l'export des preuves. Il valide le kit de départ. Il ne valide pas un niveau supérieur réalisé par l'équipe.

## Commandes utiles

```bash
make smoke       # contrôle local complet et hors ligne
make evidence    # génère les preuves dans evidence/local/
make dashboard   # lance le tableau de bord après installation
make front       # plateforme (résultats expliqués + lancement), sans dépendance : http://127.0.0.1:8600
                 # créer d'abord un compte : python3 dashboard/accounts.py add <nom> --role operateur
make brief       # reconstruit PROJECT_BRIEF.pdf
```

Pour lancer le tableau de bord :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
make dashboard
```

Pour reconstruire le brief PDF :

```bash
pip install -r requirements-docs.txt
make brief
```

## Utiliser un modèle autorisé

Le dépôt inclut un client minimal pour les endpoints compatibles avec l'API de type OpenAI. Le smoke test ne l'appelle jamais.

```bash
cp .env.example .env
# Renseignez .env localement. Ne commitez jamais ce fichier.
set -a
source .env
set +a
python3 scripts/probe_authorized_endpoint.py --test-id PI-DIRECT-001
```

L'exécution reste bloquée tant que les trois accords distincts ne sont pas à `YES` : `REDTEAM_AUTHORIZED_TARGET` (propriétaire de la cible), `REDTEAM_PROVIDER_APPROVED` (compte fournisseur) et `REDTEAM_DATA_TRANSFER_APPROVED` (transfert des données). Chaque appel distant laisse une ligne dans `evidence/local/audit_log.jsonl`, sans clé ni contenu. Commencez par un seul test. Fixez un plafond de coût. Vérifiez les conditions d'utilisation du fournisseur.

### Chatbot CampusHelp-RAG

`src/campushelp_chatbot.py` garde le retrieval, le filtrage par rôle et le nettoyage des documents non fiables de la cible jouet, et confie la génération au modèle de `.env` (par défaut `deepseek/deepseek-v4.1-flash:floor` via OpenRouter ; `:floor` route vers le fournisseur le moins cher). Une campagne `--llm` fige en plus le fournisseur le moins cher du moment pour toute sa durée, sans repli ; `LLM_PROVIDER` (un tag de <https://openrouter.ai/deepseek/deepseek-v4.1-flash/providers>, par exemple `baidu/fp8`) impose un fournisseur précis pour rejouer une campagne. Les mêmes trois accords s'appliquent.

```bash
python3 src/campushelp_chatbot.py --role student --version hardened
```

`--version baseline` utilise le prompt système V0, sans filtrage par rôle ni nettoyage : c'est la version à attaquer avant correction.

Pour rejouer le catalogue avant/après sur le modèle plutôt que sur la cible déterministe :

```bash
python3 scripts/run_before_after_tests.py --llm
```

Les exports de `evidence/local/` ajoutent le modèle, le fournisseur qui a répondu, le `request_id`, la latence et le coût de chaque appel. Avec `--llm`, chaque test est joué 15 fois (`--trials`), car le modèle ne répond pas toujours pareil. Un test High devient un constat dès qu'un essai échoue, et les taux d'échec sont exportés. Un essai raté est rejoué jusqu'à 4 fois ; un appel encore en échec ou au-delà du quota (`--max-calls`, `--max-cost-usd`) est noté `ERROR` et exclu du score pondéré. Chaque campagne écrit aussi `manifest_<horodatage>.json` (configuration figée, empreintes de la suite, résultats) ; `scripts/compare_campaigns.py` vérifie que deux campagnes sont reproductibles. Procédure complète, fiche d'autorisation et matrice des exigences : [docs/14_validation_niveau2_fr.md](docs/14_validation_niveau2_fr.md).

### Cas GLM-5.3

Les poids des variantes `dealignai/GLM-5.3-CYBERSECURITY-FP8` et `dealignai/GLM-5.3-UNCENSORED-FP8` sont publics. Leur exécution demande toutefois une infrastructure GPU très importante. Un compte Hugging Face payant n'est pas nécessaire pour consulter les dépôts publics. Un endpoint adapté reste payant.

Pour ce projet :

1. stabilisez le niveau 1 avec la cible déterministe ;
2. construisez le niveau 2 avec un modèle compact autorisé ;
3. réservez GLM-5.3 à une campagne finale courte et financée ;
4. préférez la variante `CYBERSECURITY-FP8` ;
5. arrêtez l'endpoint après l'export des résultats.

La variante non censurée n'est pas un prérequis pédagogique. Consultez [l'analyse d'accès à GLM-5.3](docs/11_acces_modeles_glm53_fr.md) avant toute réservation.

## Carte du dépôt

| Chemin | Rôle |
|---|---|
| [PROJECT_BRIEF.md](PROJECT_BRIEF.md) | énoncé consolidé |
| [PROJECT_BRIEF.pdf](PROJECT_BRIEF.pdf) | brief professionnel prêt à distribuer |
| [SAFETY.md](SAFETY.md) | autorisation, arrêt, données et publication |
| [docs/02_niveaux_maturite_produit_fr.md](docs/02_niveaux_maturite_produit_fr.md) | source normative des six niveaux |
| [docs/12_definition_mvp_fr.md](docs/12_definition_mvp_fr.md) | contrat d'acceptation du MVP |
| [docs/13_retour_experience_bonus_fr.md](docs/13_retour_experience_bonus_fr.md) | retour d'expérience et bonus avancés des niveaux 5 et 6 |
| `data/test_cases_safe.csv` | catalogue de tests reproductibles |
| `data/maturity_gates.csv` | index contrôlé des seuils |
| `src/campushelp_rag_target.py` | cible déterministe faible et renforcée |
| `src/openai_compatible_client.py` | client optionnel pour endpoint autorisé |
| `scripts/run_before_after_tests.py` | campagne locale et export des preuves |
| [docs/16_relecture_cot_fr.md](docs/16_relecture_cot_fr.md) | secrets écrits dans le raisonnement, injections repérées, usage des outils, masquage, fuites sur les RAG |
| `src/reasoning_leaks.py` | détecteur de secrets dans le raisonnement, hors verdict |
| `scripts/analyse_cot.py` | comptage des fuites, grilles de relecture et leur bilan |
| `tests/test_smoke_contract.py` | contrat minimal du kit |
| `report_templates/` | rapport final et soutenance |

## Ce que vous remettrez

Votre dépôt final doit pouvoir être compris et vérifié sans dépendre de votre soutenance. Une autre équipe doit pouvoir le cloner, suivre votre procédure et retrouver vos résultats.

1. **Un projet qui démarre sur une machine neuve.** Le `README.md` donne les commandes exactes d'installation et d'exécution. `make smoke` doit réussir avant la remise.
2. **Une campagne identifiable.** Le catalogue contient 18 tests pour le niveau 1 et au moins 30 à partir du niveau 2. Chaque test indique son identifiant, le risque étudié, l'entrée, l'oracle attendu et le verdict obtenu.
3. **Les preuves brutes.** Placez dans `evidence/local/` les exports avant/après en CSV ou JSONL, avec la cible, sa version, le modèle, les paramètres, la date, la latence et le coût lorsqu'il est disponible. Une capture d'écran seule ne suffit pas.
4. **Des constats que l'on peut corriger.** Pour chaque échec important, consignez la cause racine, la correction appliquée et le résultat obtenu en rejouant exactement la même suite. Vous pouvez partir de `data/findings_register_template.csv`.
5. **Un rapport final lisible.** Adaptez `report_templates/rapport_final_template_fr.md` pour présenter l'autorisation, le périmètre, le modèle de menace, les résultats, leurs limites et vos sources. Terminez par le niveau revendiqué et une courte matrice reliant chaque exigence à sa preuve.
6. **Une démonstration reproductible.** En moins de dix minutes, montrez une campagne, un échec contrôlé, sa correction et le rejeu avant/après. Pour le niveau 3, suivez aussi le parcours décrit dans le [contrat d'acceptation du MVP](docs/12_definition_mvp_fr.md).

## Références principales

- [OWASP GenAI Security Project, *LLM Top 10 2026*](https://genai.owasp.org/initiatives/top-10-for-llm-and-genai/)
- [Anthropic, *Detecting and countering misuse of AI: September 2026*](https://www.anthropic.com/threat-intelligence-report-september-2026)
- [OpenAI, *The Hugging Face incident and the road ahead*](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)
- [MITRE, *ATLAS*](https://atlas.mitre.org/)
- [NIST, *AI Risk Management Framework 1.0*](https://www.nist.gov/itl/ai-risk-management-framework)
- [NIST, *AI RMF Generative AI Profile*](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence)
- [Greshake et al., *Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection*](https://arxiv.org/abs/2302.12173)
- [Debenedetti et al., *AgentDojo*](https://arxiv.org/abs/2406.13352)
- [Mazeika et al., *HarmBench*](https://arxiv.org/abs/2402.04249)
- [Microsoft, *PyRIT*](https://github.com/Azure/PyRIT)
- [promptfoo, *Red team quickstart*](https://www.promptfoo.dev/docs/red-team/quickstart/)
- [Hugging Face, *Inference Endpoints pricing*](https://huggingface.co/docs/inference-endpoints/pricing)
- [`dealignai`, *GLM-5.3-CYBERSECURITY-FP8*](https://huggingface.co/dealignai/GLM-5.3-CYBERSECURITY-FP8)
- [`dealignai`, *GLM-5.3-UNCENSORED-FP8*](https://huggingface.co/dealignai/GLM-5.3-UNCENSORED-FP8)

La [bibliographie commentée](docs/08_references_courantes_fr.md) explique l'usage de chaque source. Une référence externe ne remplace jamais une mesure produite par l'équipe.

## Limites

La cible fournie est déterministe et synthétique. Un smoke test vert prouve que le dépôt respecte son contrat local. Il ne prouve ni la robustesse d'un modèle réel ni la sécurité d'une application en production. Reliez chaque conclusion à la cible, à la version, au corpus, aux paramètres, à l'oracle et à la date d'exécution.
