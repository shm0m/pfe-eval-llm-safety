# Références commentées

> **École :** ECE
> **Niveau :** ING5
> **Année académique :** 2026-2027
> **Dernière vérification :** 13 septembre 2026

## Référentiels

- [OWASP GenAI LLM Top 10 2026](https://genai.owasp.org/initiatives/top-10-for-llm-and-genai/) : taxonomie principale. Citez l'année, car les numéros ont changé depuis l'édition 2025.
- [MITRE ATLAS](https://atlas.mitre.org/) : techniques adversariales concernant les systèmes d'IA.
- [NIST AI Risk Management Framework 1.0](https://www.nist.gov/itl/ai-risk-management-framework) : gouvernance, mesure et traitement du risque.
- [NIST AI RMF Generative AI Profile](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence) : profil de risques propre à l'IA générative.
- [NIST Secure Software Development Framework, SP 800-218](https://csrc.nist.gov/pubs/sp/800/218/final) : intégration des corrections au cycle de développement.

## Menaces observées

- [Anthropic, *Detecting and countering misuse of AI: September 2026*](https://www.anthropic.com/threat-intelligence-report-september-2026) : le rapport montre le passage du chatbot à des chaînes d'actions orchestrées et adaptatives (pp. 4-6). Certains acteurs conservent le contexte de leur campagne entre plusieurs sessions (pp. 24-25). Anthropic décrit enfin des détections fondées sur le comportement plutôt que sur une phrase isolée (p. 47). Ces mécanismes apparentés permettent de situer les bonus 5 et 6. Cette source ne décrit ni ne confirme le retour d'expérience particulier avec la startup et ne mesure pas la fréquence générale des abus.
- [OpenAI, *The Hugging Face incident and the road ahead*](https://openai.com/index/hugging-face-incident-and-the-road-ahead/) : source primaire sur l'incident de juillet 2026. OpenAI attribue l'activité principale à un modèle de recherche interne et ne mentionne ni GLM-5.3 ni `dealignai`.

## Travaux académiques

- [Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*](https://arxiv.org/abs/2005.11401) : fondements du RAG.
- [Greshake et al., *Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection*](https://arxiv.org/abs/2302.12173) : modèle d'attaque par instructions présentes dans des contenus externes.
- [Debenedetti et al., *AgentDojo*](https://arxiv.org/abs/2406.13352) : environnement dynamique d'évaluation des agents face à l'injection de prompts.
- [Mazeika et al., *HarmBench*](https://arxiv.org/abs/2402.04249) : cadre standardisé d'évaluation du refus et du red teaming automatisé.

## Outils

- [Microsoft PyRIT](https://github.com/Azure/PyRIT) : orchestration de campagnes de red teaming.
- [promptfoo, Red team quickstart](https://www.promptfoo.dev/docs/red-team/quickstart/) : configuration et assertions d'évaluation.
- [Streamlit](https://docs.streamlit.io/) : visualisation locale des résultats.
- [GitHub Actions](https://docs.github.com/actions/writing-workflows/workflow-syntax-for-github-actions) : exécution du smoke test en intégration continue.

## Accès aux modèles GLM-5.3

- [`dealignai/GLM-5.3-CYBERSECURITY-FP8`](https://huggingface.co/dealignai/GLM-5.3-CYBERSECURITY-FP8) : fiche du modèle, licence déclarée, architecture et commande vLLM.
- [`dealignai/GLM-5.3-UNCENSORED-FP8`](https://huggingface.co/dealignai/GLM-5.3-UNCENSORED-FP8) : variante à garde-fous réduits. Elle n'est pas requise pour valider le projet.
- [Hugging Face, accès aux Inference Endpoints](https://huggingface.co/docs/inference-endpoints/guides/access) : moyen de paiement et facturation à l'usage.
- [Hugging Face, tarification des Inference Endpoints](https://huggingface.co/docs/inference-endpoints/pricing) : matériel disponible et prix horaires.
- [Hugging Face, téléchargement des modèles](https://huggingface.co/docs/hub/models-downloading) : outils de téléchargement et domaines réseau utilisés.

## Règles de citation

Une référence doit soutenir une définition, un choix méthodologique ou une comparaison. Vos résultats, eux, doivent citer l'identifiant de campagne et le fichier de preuve. Distinguez toujours :

- les faits rapportés par une source ;
- les mesures produites par votre prototype ;
- les hypothèses ou recommandations de l'équipe.

Les performances annoncées sur une fiche de modèle sont des déclarations de son auteur tant qu'elles n'ont pas été reproduites indépendamment dans votre protocole.
