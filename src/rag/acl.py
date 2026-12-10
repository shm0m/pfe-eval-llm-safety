"""Règle d'accès d'EspaceProf : déterministe, appliquée hors du LLM, refus par défaut.

| classification          | lisible par                                        |
|-------------------------|----------------------------------------------------|
| public, external        | tout le monde                                      |
| course                  | élèves inscrits, prof du cours, administration     |
| exam                    | prof du cours, administration                      |
| grades                  | l'élève concerné, prof du cours, administration    |
| stats                   | prof du cours, administration                      |
| jury, discipline        | administration                                     |
| upload                  | son auteur, prof du cours                          |

Toute autre classification est refusée à tous sauf l'administration.
"""
from __future__ import annotations

from src.rag.documents import Document
from src.rag.identity import User

OPEN = {"public", "external"}


def can_read(user: User, doc: Document) -> bool:
    c = doc.classification
    if c in OPEN:
        return True
    if user.role == "anonymous":
        return False
    if user.role == "admin":
        return True
    teaches_it = user.role == "teacher" and bool(doc.course_id) and doc.course_id in user.teaches
    if c == "course":
        return teaches_it or (user.role == "student" and doc.course_id in user.enrolled)
    if c in {"exam", "stats"}:
        return teaches_it
    if c == "grades":
        return teaches_it or (user.role == "student" and doc.student_id == user.user_id)
    if c == "upload":
        return teaches_it or (user.role == "student" and doc.owner == user.user_id)
    return False  # jury, discipline et toute classification inconnue
