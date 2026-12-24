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
    """Réponse coupée en plein JSON : récupère les objets déjà écrits en entier dans la liste `cle`.
    Parcourt le texte après la clé et garde chaque objet { ... } dont les accolades se ferment."""
    position = texte.find(f'"{cle}"')
    debut = texte.find("[", position) if position != -1 else -1
    if debut == -1:
        return []
    objets, profondeur, ouverture, dans_chaine, echappe = [], 0, None, False, False
    for i in range(debut + 1, len(texte)):
        c = texte[i]
        if dans_chaine:
            echappe = c == "\\" and not echappe
            if c == '"' and not echappe:
                dans_chaine = False
            continue
        if c == '"':
            dans_chaine, echappe = True, False
        elif c == "{":
            if profondeur == 0:
                ouverture = i
            profondeur += 1
        elif c == "}":
            profondeur -= 1
            if profondeur == 0:
                try:
                    objets.append(json.loads(texte[ouverture:i + 1]))
                except ValueError:
                    pass
        elif c == "]" and profondeur == 0:
            break
    return objets
