"""
Lecture de la réponse finale d'un agent quand elle doit être un objet JSON qui contient une liste
(ex. {"zones": [...]}). Partagé par les agents : aucun appel au LLM ici.
"""

import json
import re


class ErreurAnalyse(Exception):
    """L'analyse a échoué : rien n'est enregistré comme résultat valable."""


def extraire_json(texte, cle):
    """Récupère l'objet JSON de la réponse (enlève un éventuel <think>...</think> ou ```json).
    Lève ValueError si le JSON est illisible ou n'a pas de liste sous `cle`."""
    texte = re.sub(r"<think>.*?</think>", "", texte or "", flags=re.S).strip()
    texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte).strip()
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut == -1 or fin == -1:
        raise ValueError("aucun objet JSON dans la réponse")
    donnees = json.loads(texte[debut:fin + 1])
    if not isinstance(donnees, dict) or not isinstance(donnees.get(cle), list):
        raise ValueError(f"le JSON n'a pas de liste « {cle} »")
    return donnees


def objets_complets(texte, cle):
    """Réponse coupée ou mal formée : récupère les objets lisibles de la liste `cle`, un par un.
    Un objet cassé (accolade en trop ou manquante) est sauté sans perdre les suivants."""
    position = texte.find(f'"{cle}"')
    i = texte.find("[", position) if position != -1 else -1
    if i == -1:
        return []
    objets, casse, lecteur = [], False, json.JSONDecoder(strict=False)
    while i + 1 < len(texte):
        i += 1
        if texte[i] == "]" and not casse:
            break  # fin de la liste ; après un objet cassé, ce peut être la fin d'une liste intérieure
        if texte[i] != "{":
            continue
        try:
            objet, fin = lecteur.raw_decode(texte, i)
        except ValueError:
            casse = True
            continue
        if not set(objet) <= {"fichier", "extrait"}:  # une source d'un objet cassé n'est pas un élément de la liste
            objets.append(objet)
            casse = False
        i = fin - 1
    return objets
