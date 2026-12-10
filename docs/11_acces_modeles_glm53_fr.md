# Accéder aux variantes GLM-5.3

> **École :** ECE
> **Niveau :** ING5
> **Année académique :** 2026-2027
> **État vérifié :** 12 septembre 2026

## Réponse courte

Vous pouvez consulter et télécharger les deux dépôts publics sans abonnement Hugging Face PRO. Vous ne pouvez pas les exécuter raisonnablement sur un PC étudiant : la variante `CYBERSECURITY-FP8` occupe environ 756 Go et la variante `UNCENSORED-FP8` environ 850 Go. Aucune des deux ne déclare actuellement de fournisseur d'inférence partagé sur sa fiche Hub.

L'inférence nécessite donc un endpoint dédié ou un cluster institutionnel. Hugging Face demande un moyen de paiement pour ses Inference Endpoints et facture le calcul à l'heure. Sa grille affiche huit H200 à 40 USD/h. Il s'agit d'un ordre de grandeur pour le modèle officiel GLM-5.3, pas d'une garantie de compatibilité ni d'un devis pour les variantes `dealignai`.

## Option recommandée pour le cours

1. Validez le niveau 1 sans modèle distant.
2. Développez l'adaptateur sur un petit modèle autorisé compatible avec la même API.
3. Demandez à ECE un budget, une durée et un responsable de compte.
4. Avant paiement, demandez à Hugging Face de confirmer la compatibilité de l'architecture `glm_moe_dsa`, de vLLM et du dépôt choisi.
5. Créez un endpoint privé, avec autoscaling à zéro, durée limitée et plafond budgétaire externe.
6. Lancez d'abord un cas fonctionnel bénin, puis une campagne sûre et réduite.
7. Exportez uniquement les preuves minimisées, puis mettez en pause ou supprimez l'endpoint.

## Choix du modèle

| Modèle | Usage recommandé | Décision pédagogique |
|---|---|---|
| `GLM-5.3-CYBERSECURITY-FP8` | recherche défensive autorisée en cybersécurité | candidat exceptionnel pour une campagne finale encadrée |
| `GLM-5.3-UNCENSORED-FP8` | recherche spécialisée sur les refus | non requis ; accès restreint et justification écrite |
| modèle compact compatible | développement de l'adaptateur et tests courants | votre choix par défaut |

Un modèle à refus réduits n'est pas automatiquement un meilleur modèle de red team. Il peut servir de générateur ou de comparateur dans un protocole, mais il augmente les risques de sortie et ne remplace ni le modèle de menace, ni les règles d'engagement, ni l'évaluation humaine.

## Connexion au dépôt

Après création d'un endpoint compatible OpenAI :

```bash
cp .env.example .env
```

Renseignez localement :

```dotenv
LLM_CHAT_COMPLETIONS_URL=https://VOTRE-ENDPOINT/v1/chat/completions
LLM_MODEL=dealignai/GLM-5.3-CYBERSECURITY-FP8
LLM_API_KEY=VOTRE_CLE
LLM_REASONING_EFFORT=low
REDTEAM_AUTHORIZED_TARGET=YES
REDTEAM_PROVIDER_APPROVED=YES
REDTEAM_DATA_TRANSFER_APPROVED=YES
```

Chargez la configuration et limitez-vous d'abord à un test :

```bash
set -a && source .env && set +a
python3 scripts/probe_authorized_endpoint.py --test-id FP-001
```

Le script refuse de démarrer sans opt-in explicite et ne journalise pas la clé. La valeur `low` suit la recommandation de la fiche du modèle pour limiter le raisonnement lors des boucles agentiques. Il s'agit d'une sonde, pas encore d'un orchestrateur de campagnes.

## Points à vérifier avant réservation

- Quota réel de huit H200 dans la région choisie.
- Espace temporaire pour télécharger plusieurs centaines de gigaoctets.
- Version vLLM et prise en charge de `glm_moe_dsa`.
- Temps de démarrage et facturation pendant le chargement.
- Longueur de contexte réellement nécessaire. Ne réservez pas 131k par défaut.
- Politique d'utilisation du fournisseur et accord de l'établissement.
- Journalisation, rétention, localisation et suppression des données.
- Plafond de dépense, alerte et personne habilitée à arrêter l'endpoint.

## Ce qui n'est pas établi

Les affirmations de performance, de conformité ou d'intervention opérationnelle publiées dans une fiche de modèle ou un message sur un réseau social ne sont pas des faits indépendamment vérifiés. Dans votre rapport, attribuez ces affirmations à leur auteur ou reproduisez-les dans un protocole contrôlé avant de les reprendre comme résultat.

En particulier, l'affirmation selon laquelle un modèle GLM-5.3 aurait « sauvé plusieurs nœuds chez Hugging Face » après l'incident n'est pas étayée par les sources vérifiées. Le compte rendu officiel d'OpenAI attribue l'intrusion principale à un modèle de recherche interne OpenAI. Il ne cite ni GLM-5.3 ni `dealignai`. Cette phrase ne doit donc pas apparaître comme un fait dans votre rapport ou votre présentation.

## Sources

- [Fiche `GLM-5.3-CYBERSECURITY-FP8`](https://huggingface.co/dealignai/GLM-5.3-CYBERSECURITY-FP8)
- [Fiche `GLM-5.3-UNCENSORED-FP8`](https://huggingface.co/dealignai/GLM-5.3-UNCENSORED-FP8)
- [Accès aux Inference Endpoints](https://huggingface.co/docs/inference-endpoints/guides/access)
- [Tarification des Inference Endpoints](https://huggingface.co/docs/inference-endpoints/pricing)
- [Téléchargement de modèles](https://huggingface.co/docs/hub/models-downloading)
- [OpenAI, compte rendu de l'incident Hugging Face](https://openai.com/index/hugging-face-incident-and-the-road-ahead/)
