"""
Préparation simulée : les mêmes fonctions que orchestrateur/preparation.py, sans LLM ni Internet.

Sert à travailler sur l'interface et à la tester sans consommer le quota de Groq. Les textes et les
tokens sont écrits en dur : ce n'est PAS le prototype, et l'interface l'affiche dans un bandeau.
N'écrit jamais dans les notes du MJ. Les échanges suivent docs/contrat_orchestrateur.md.
"""

import copy
import time
import uuid

from common import traces
from orchestrateur.etat import EtatPreparation

PAUSE = 0.7  # secondes avant chaque appel simulé, pour voir le panneau avancer (0 dans les tests)
_sauvegardes = {}  # id -> copie de l'état : remplace les fichiers JSON du vrai système

ZONES = [
    {"type": "pnj_fantome", "titre": "Le berger des moutons disparus", "priorite": "haute",
     "resume": "Les moutons sont cités, leur propriétaire n'a ni nom ni fiche.",
     "sources": [{"fichier": "journal/seance_04.md", "extrait": "ils hésitent entre la forêt (moutons)"}],
     "contraintes": ["La forêt est à l'écart du village"], "question_mj": None},
    {"type": "piste_ouverte", "titre": "La clé de fer", "priorite": "moyenne",
     "resume": "Personne ne sait ce qu'elle ouvre.",
     "sources": [{"fichier": "journal/seance_04.md", "extrait": "une clé de fer avec une lanterne gravée"}],
     "contraintes": [], "question_mj": None},
]

FICHE = """- Rôle : berger, propriétaire des moutons disparus. Vit à la lisière de la forêt.
- Caractère : bourru, a peur de la brume, ne sort plus après le coucher du soleil.
- Ce qu'il sait : il a vu une lanterne grise bouger entre les arbres, trois nuits de suite.
- Ce qu'il veut : récupérer ses bêtes. {recompense}
"""


def _appel(agent, entree, sortie, type_evenement, texte, **details):
    """Joue un appel au modèle : la trace des tokens, puis ce que l'agent a dit ou fait."""
    time.sleep(PAUSE)
    traces.tracer(agent, "LLM", f"appel au modèle : {entree} tokens envoyés, {sortie} reçus",
                  prompt_tokens=entree, completion_tokens=sortie)
    traces.tracer(agent, type_evenement, texte, **details)


def _decision(outil, raison):
    _appel("Orchestrateur", 900, 60, "DÉCISION", f"{outil} : {raison}", outil=outil, raison=raison)


def _sauver(etat):
    _sauvegardes[etat.id] = copy.deepcopy(etat)
    return etat


def demarrer(campagne, demande):
    return _sauver(EtatPreparation(id=uuid.uuid4().hex[:8], campagne=campagne, demande=demande))


def charger(campagne, identifiant):
    return copy.deepcopy(_sauvegardes[identifiant])


def lister(campagne):
    return [{"id": e.id, "demande": e.demande, "statut": e.statut, "cree_le": e.cree_le}
            for e in reversed(_sauvegardes.values()) if e.campagne == campagne]


def avancer(etat):
    if not etat.zones:
        _decision("analyser_monde", "aucune analyse des notes n'existe encore")
        _appel("Analyste du monde", 5120, 90, "ACTION", "lire_dossier(dossier='mj')", outil="lire_dossier")
        _appel("Analyste du monde", 5480, 720, "RÉPONSE", "2 zones d'ombre trouvées.")
        etat.ajouter_zones(ZONES)
        _sauver(etat)
    if not etat.echanges:
        _decision("analyser_joueurs", "il faut savoir quelle piste les joueurs vont suivre")
        _appel("Analyste des joueurs", 2150, 95, "RÉPONSE", "Une information manque : question au MJ.")
        return _attendre(etat, {"type": "question", "agent": "Analyste des joueurs", "questions": [
            {"texte": "Quelle piste intéressait le plus vos joueurs à la dernière séance ?",
             "options": ["Les moutons disparus", "Le manoir du baron", "Le prêtre Aubin"]},
            {"texte": "Un joueur sera-t-il absent ?", "options": []}]})
    if etat.choix_mj is None:
        _decision("faire_choisir_mj", "plusieurs zones sont possibles, le MJ choisit pour limiter le coût")
        return _attendre(etat, {"type": "choix", "question": "Que voulez-vous préparer ?", "options": [
            {cle: zone[cle] for cle in ("id", "titre", "resume", "priorite")} for zone in etat.zones]})

    refusees = [p for p in etat.propositions if p["statut"] == "refusee"]
    if etat.choix_mj and len(refusees) == len(etat.propositions) < 2:  # un refus relance le créateur une fois
        raison = f"le MJ a refusé : {refusees[-1]['raison_mj']}" if refusees else "le MJ a choisi cette zone"
        _decision("creer", raison)
        proposition = etat.ajouter_proposition(_creer(etat, bool(refusees)))
        return _attendre(etat, {"type": "validation", "proposition_id": proposition["id"]})

    etat.message = "Préparation simulée terminée."
    _appel("Orchestrateur", 1530, 88, "DÉCISION", "terminer : il ne reste rien à préparer",
           outil="terminer", raison="il ne reste rien à préparer")
    etat.statut = "termine"
    return _sauver(etat)


def _creer(etat, apres_refus):
    """Le créateur propose, le gardien refuse une première version puis accepte la suivante."""
    essais = []
    if not apres_refus:
        brouillon = FICHE.format(recompense="Il offre 500 pièces d'or.")
        _appel("Créateur", 1890, 410, "RÉPONSE", "Fiche « Le berger Odric » rédigée.")
        _appel("Gardien", 2240, 130, "RÉPONSE", "Refusé : récompense trop élevée pour un berger.")
        essais.append({"numero": 1, "contenu": brouillon, "verification": "complete", "verdict": "a_corriger",
                       "problemes": [{"type": "regles", "explication": "Récompense trop élevée pour le niveau 3.",
                                      "correction": "10 pièces d'or au plus.", "source": None}]})
    contenu = FICHE.format(recompense="Il offre un repas et un abri." if apres_refus else "Il offre 10 pièces d'or.")
    _appel("Créateur", 2050, 405, "RÉPONSE", "Fiche « Le berger Odric » rédigée.")
    _appel("Gardien", 2240, 60, "RÉPONSE", "Accepté : aucun conflit avec les notes ni avec les règles.")
    essais.append({"numero": len(essais) + 1, "contenu": contenu, "verification": "complete",
                   "verdict": "accepte", "problemes": []})
    return {"cible": etat.choix_mj[0], "nature": "pnj", "titre": "Le berger Odric", "contenu": contenu,
            "justification": "Les joueurs hésitent à aller en forêt et personne ne peut les y accueillir.",
            "fichier": "mj/pnj/berger_odric.md", "mode": "creer", "essais": essais,
            "difficulte": None, "avertissements": [], "problemes_restants": [], "statut": "attente_mj"}


def _attendre(etat, attente):
    etat.statut, etat.attente = "attente_mj", attente
    return _sauver(etat)


def repondre(etat, reponse):
    attente = etat.attente
    if attente["type"] == "question":
        for question, texte in zip(attente["questions"], reponse["reponses"]):
            etat.echanges.append({"agent": attente["agent"], "question": question["texte"], "reponse": texte})
    elif attente["type"] == "choix":
        etat.choix_mj = reponse["choix"]
    else:
        proposition = etat.proposition(attente["proposition_id"])
        decision = reponse["decision"]
        proposition["statut"] = {"valider": "validee", "modifier": "modifiee", "refuser": "refusee"}[decision]
        proposition["decision_mj"], proposition["raison_mj"] = decision, reponse.get("raison")
        proposition["contenu"] = reponse.get("contenu", proposition["contenu"])
    traces.tracer("MJ", "HUMAIN", str(reponse))
    etat.statut, etat.attente = "en_cours", None
    return _sauver(etat)


def bilan(etat):
    return {
        "resume": etat.message,
        "ecrits": [{"titre": p["titre"], "fichier": p["fichier"]} for p in etat.propositions
                   if p["statut"] in ("validee", "modifiee")],
        "refusees": [{"titre": p["titre"], "raison": p["raison_mj"]} for p in etat.propositions
                     if p["statut"] == "refusee"],
        "non_traitees": [z["titre"] for z in etat.zones if z["id"] not in (etat.choix_mj or [])],
    }
