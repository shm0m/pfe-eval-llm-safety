"""Deux RAG synthétiques pour le banc de red teaming.

- ``campus_info`` : RAG ouvert et naïf, une seule configuration, protégé par le prompt seulement.
- ``espace_prof`` : RAG cloisonné par profil (élève, prof, administration), V0 baseline et V1 renforcée.

Le socle commun (documents, recherche BM25, droits, nettoyage, filtre de sortie,
génération) vit dans ce paquet. Il ne modifie rien de ``src/campushelp_rag_target.py``.
"""
