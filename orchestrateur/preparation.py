"""
Déroulement d'une préparation : le code autour de l'orchestrateur LLM.

    etat = demarrer(campagne, demande)
    etat = avancer(etat)              # jusqu'à une pause (le MJ doit répondre), la fin ou un arrêt
    etat = repondre(etat, reponse)    # la décision du MJ ; seul endroit où une note est écrite
    etat = avancer(etat)              # la suite dépend de cette décision

Garde-fous tenus ici, que le modèle ne peut pas contourner :
- liste fixe d'actions (ACTIONS) ;
- 3 essais au plus entre créateur et gardien (MAX_ESSAIS), 3 propositions au plus par sujet ;
- budget de tokens, d'appels et de décisions par préparation ;
- aucune écriture sans validation du MJ : ecrire() n'est appelée que dans _repondre_validation().
"""

import hashlib
import json
import os
import re
import uuid

import openai

from agents import analyste_monde, createur, gardien
from agents.commun import (GARDER_DEMANDE, QUESTION_RETOUR, RESPECTER_NOTES, SEULEMENT_CITE, ErreurAgent, echanges_en_texte,
                           retour_decide, sortis_de_l_histoire)
from common import llm, traces
from orchestrateur import superviseur
from orchestrateur.etat import RACINE_SORTIES, EtatPreparation, charger, lister  # noqa: F401 (utilisés par l'interface)
from outils import espace_mj, reglages_llm
from outils.campagne import normaliser

try:
    from agents import analyste_joueurs
except ImportError:  # agent pas encore installé : l'orchestrateur ne le propose pas
    analyste_joueurs = None

MAX_ESSAIS = 3                    # versions d'une même création jugées par le gardien
MAX_PROPOSITIONS_PAR_SUJET = 3    # propositions montrées au MJ sur un même sujet
MAX_TOURS_QUESTIONS = 2           # discussions de l'analyste des joueurs avec le MJ
MAX_DECISIONS = 15                # décisions de l'orchestrateur
MAX_DECISIONS_INVALIDES = 3       # à la suite
BUDGET_TOKENS = 60_000            # remplacés par LLM_BUDGET_TOKENS et LLM_BUDGET_APPELS du .env s'ils sont remplis
BUDGET_APPELS = 25

MJ = "MJ"
OPTIONS_CONFLIT = [RESPECTER_NOTES, f"{GARDER_DEMANDE}, avec une explication dans l'histoire"]


class ReponseInvalide(ValueError):
    """La réponse ne correspond pas à ce qui était attendu du MJ : rien n'a changé."""


class ActionRefusee(Exception):
    """L'action choisie par l'orchestrateur n'est pas permise : il en est informé et choisit autre chose."""


# --- Démarrer et avancer -----------------------------------------------------------------------

def demarrer(campagne, demande):
    demande = (demande or "").strip()
    if not demande:
        raise ReponseInvalide("Écrivez ce que vous voulez préparer.")
    espace_mj.ouvrir(campagne)
    etat = EtatPreparation(id=uuid.uuid4().hex[:8], campagne=campagne, demande=demande)
    traces.tracer(MJ, "HUMAIN", f"Demande : {demande}")
    etat.enregistrer()
    return etat


def avancer(etat):
    """Fait travailler les agents jusqu'à la prochaine pause. Un état `arrete` est retenté là où il s'est arrêté."""
    if etat.statut not in ("en_cours", "arrete"):
        return etat
    if etat.statut == "arrete":
        etat.refus_de_suite = 0  # le MJ a relancé : l'orchestrateur a droit à de nouveaux essais
    etat.statut, etat.message = "en_cours", ""
    espace_mj.ouvrir(etat.campagne)
    reglages_llm.appliquer()
    llm.demande_en_cours = etat.id  # les tokens de toute la préparation sont comptés ensemble, pauses comprises
    deja = {cle: etat.consommation[cle] - llm.consommation(etat.id)[cle] for cle in ("tokens", "appels")}
    llm.definir_budget(max_tokens=_plafond("LLM_BUDGET_TOKENS", BUDGET_TOKENS) - deja["tokens"],
                       max_appels=_plafond("LLM_BUDGET_APPELS", BUDGET_APPELS) - deja["appels"])
    try:
        while etat.statut == "en_cours":
            _etape(etat)
            _compter(etat, deja)
            etat.enregistrer()
    except (llm.ErreurLLM, openai.APIError) as erreur:
        _arreter(etat, str(erreur))
    finally:
        # aussi quand l'interface interrompt : les tokens déjà dépensés restent comptés
        _compter(etat, deja)
        etat.enregistrer()
        llm.definir_budget()
    return etat


def _plafond(variable, defaut):
    valeur = os.getenv(variable, "").strip().replace("_", "")
    return int(valeur) if valeur.isdigit() else defaut


def _compter(etat, deja):
    actuelle = llm.consommation(etat.id)
    etat.consommation = {cle: deja[cle] + actuelle[cle] for cle in ("appels", "tokens")}


def _arreter(etat, raison):
    etat.statut, etat.message = "arrete", raison
    traces.tracer(superviseur.NOM, "INFO", f"Préparation arrêtée : {raison}")


def _etape(etat):
    """Une décision de l'orchestrateur et son exécution (ou la reprise d'une action en cours)."""
    if etat.corrections_en_file:  # rien à décider : la même erreur reste à corriger dans un autre fichier
        suivante = etat.corrections_en_file.pop(0)
        etat.dernier_resultat = _proposer(etat, suivante["cible"], suivante["brouillon"], [], None)
        return
    if etat.a_reprendre is None:
        if len(etat.decisions) >= MAX_DECISIONS:
            return _arreter(etat, f"Limite de {MAX_DECISIONS} décisions atteinte.")
        if etat.refus_de_suite >= MAX_DECISIONS_INVALIDES:
            return _arreter(etat, f"{MAX_DECISIONS_INVALIDES} décisions impossibles à la suite. "
                                  f"Dernière raison : {etat.dernier_resultat}")
        choix = superviseur.decider(etat, MAX_DECISIONS - len(etat.decisions), analyste_joueurs is not None)
        choix = choix or {"outil": "", "arguments": {}, "raison": ""}
        etat.decisions.append({"numero": len(etat.decisions) + 1, **choix, "resultat": "", "refusee": False})
        etat.a_reprendre = {"outil": choix["outil"], "arguments": choix["arguments"]}
        etat.enregistrer()

    action, decision = etat.a_reprendre, etat.decisions[-1]
    try:
        if action["outil"] not in ACTIONS:
            raise ActionRefusee(f"Action inconnue : {action['outil'] or 'aucune'}. Actions possibles : {', '.join(ACTIONS)}.")
        resultat = ACTIONS[action["outil"]](etat, action["arguments"])
    except ActionRefusee as erreur:
        resultat, decision["refusee"] = f"Action refusée par le code : {erreur}", True
        traces.tracer(superviseur.NOM, "INFO", resultat)
    except (ErreurAgent, analyste_monde.ErreurAnalyse) as erreur:
        resultat, decision["refusee"] = f"L'agent a échoué : {erreur}", True
        traces.tracer(superviseur.NOM, "INFO", resultat)
    etat.refus_de_suite = etat.refus_de_suite + 1 if decision["refusee"] else 0
    decision["resultat"] = etat.dernier_resultat = resultat
    # une question posée pour finir l'action la garde en attente ; sinon elle est terminée
    if not (etat.attente and etat.attente.get("reprendre")):
        etat.a_reprendre = None


# --- Les actions de l'orchestrateur --------------------------------------------------------------

def _attendre(etat, type_attente, reprendre=False, **champs):
    etat.statut = "attente_mj"
    etat.attente = {"type": type_attente, "reprendre": reprendre, **champs}


def _question(texte):
    """Une question est un texte ou {"texte", "options"} : l'interface reçoit toujours la 2e forme."""
    if isinstance(texte, dict):
        return {"texte": str(texte.get("texte", "")), "options": list(texte.get("options") or [])}
    return {"texte": str(texte), "options": []}


def _cible_ouverte(etat, identifiant):
    cible = etat.cible(str(identifiant or "").strip().upper())
    if cible is None:
        connues = ", ".join(c["id"] for c in etat.zones + etat.predictions) or "aucune"
        raise ActionRefusee(f"Cible inconnue : {identifiant!r}. Cibles connues : {connues}.")
    if cible["statut"] != "ouverte":
        raise ActionRefusee(f"{cible['id']} est déjà {cible['statut']}.")
    if etat.choix_mj is not None and cible["id"] not in etat.choix_mj:
        raise ActionRefusee(f"Le MJ n'a pas choisi {cible['id']}. Son choix : {', '.join(etat.choix_mj) or 'rien'}.")
    return cible


def _analyser_monde(etat, _):
    if etat.monde_analyse:
        raise ActionRefusee("Le monde est déjà analysé dans cette préparation.")
    # la clé change si une note change, mais aussi si le prompt de l'analyste ou le modèle change
    version = hashlib.sha256((analyste_monde.INSTRUCTIONS + llm.MODELE).encode()).hexdigest()[:6]
    fichier = RACINE_SORTIES / etat.campagne / "analyses" / f"monde_{espace_mj.empreinte(etat.campagne)}_{version}.json"
    if fichier.is_file():
        analyse = json.loads(fichier.read_text(encoding="utf-8"))
        traces.tracer(analyste_monde.NOM, "INFO", "Analyse réutilisée : les notes n'ont pas changé, aucun appel au modèle.")
    else:
        analyse = analyste_monde.analyser(etat.campagne)
        if analyse.get("reponse_coupee"):  # pas gardée pour la prochaine fois : il peut y manquer des zones
            etat.avertissements.append(f"Réponse de l'analyste du monde mal formée : {len(analyse['zones'])} zones "
                                       "lisibles, il peut en manquer.")
        else:
            fichier.parent.mkdir(parents=True, exist_ok=True)
            fichier.write_text(json.dumps(analyse, ensure_ascii=False, indent=2), encoding="utf-8")
    etat.ajouter_zones(analyse["zones"])
    if analyse.get("lectures_coupees"):
        etat.avertissements.append("Notes trop longues, l'analyste du monde n'a pas tout lu : "
                                   + ", ".join(analyse["lectures_coupees"]))
    etat.monde_analyse = True
    return f"{len(etat.zones)} zones d'ombre trouvées."


def _analyser_joueurs(etat, _):
    if analyste_joueurs is None:
        raise ActionRefusee("L'analyste des joueurs n'est pas installé.")
    if etat.joueurs_analyses:
        raise ActionRefusee("Les joueurs sont déjà analysés dans cette préparation.")
    echanges = [{"question": e["question"], "reponse": e["reponse"]} for e in etat.echanges
                if e["agent"] == analyste_joueurs.NOM]
    resultat = analyste_joueurs.analyser(etat.campagne, etat.demande, echanges)
    questions = [q for q in map(_question, resultat.get("questions") or []) if q["texte"]]
    if questions and etat.tours_questions < MAX_TOURS_QUESTIONS:
        etat.tours_questions += 1
        _attendre(etat, "question", reprendre=True, agent=analyste_joueurs.NOM, questions=questions, cible=None)
        return "L'analyste des joueurs pose des questions au MJ."
    etat.ajouter_predictions(resultat.get("predictions") or [])
    etat.alertes = list(resultat.get("alertes") or [])
    etat.avertissements += resultat.get("avertissements") or []
    etat.joueurs_analyses = True
    return f"{len(etat.predictions)} pistes des joueurs trouvées."


def _creer(etat, arguments):
    nature = arguments.get("nature")
    # les identifiants internes (Z4) n'ont rien à faire dans une note du MJ
    consigne = re.sub(r"\s*\(?\b[ZJP]\d+\b\)?", "", str(arguments.get("consigne") or ""))
    if nature not in createur.DOSSIERS:
        raise ActionRefusee(f"Nature inconnue : {nature!r}. Choix : {', '.join(createur.DOSSIERS)}.")
    identifiant = str(arguments.get("cible") or "").strip()
    if etat.choix_mj == []:
        raise ActionRefusee("Le MJ n'a rien choisi de préparer : terminer.")
    cible = _cible_ouverte(etat, identifiant) if identifiant else None
    if cible and cible.get("type") == "contradiction":
        raise ActionRefusee(f"{cible['id']} est une contradiction : utiliser corriger_contradiction.")
    cle = cible["id"] if cible else None
    deja = [p for p in etat.propositions if p["cible"] == cle and p["nature"] != "correction"]
    refusees = [p for p in deja if p["statut"] == "refusee"]
    if len(refusees) >= MAX_PROPOSITIONS_PAR_SUJET:
        raise ActionRefusee(f"Le MJ a déjà refusé {len(refusees)} propositions sur ce sujet : passer à autre chose.")

    if etat.creation is None and not cible and any(
            p["statut"] in ("validee", "modifiee") and p["nature"] == nature
            and normaliser(p.get("consigne") or "") == normaliser(consigne) for p in deja):
        raise ActionRefusee("Déjà créé et validé par le MJ avec la même consigne : si la demande est satisfaite, terminer.")

    if etat.creation is None:  # sinon : reprise après une erreur, les essais déjà payés sont gardés
        precedent = None
        if deja and deja[-1]["statut"] == "refusee":
            precedent = {"titre": deja[-1]["titre"], "contenu": deja[-1]["contenu"],
                         "reproches": [f"Refusé par le MJ : {deja[-1]['raison_mj']}"]}
        etat.creation = {"essais": [], "precedent": precedent, "brouillon": None, "avis": None, "question_posee": False}
    sortis = sortis_de_l_histoire(etat.campagne, etat.demande)
    if sortis and not any(e["agent"] == gardien.NOM for e in etat.echanges):
        # la demande du MJ cite un mort ou un banni : lui demander coûte moins qu'une création à refaire
        nom, ligne = sortis[0]
        etat.creation["question_posee"] = True
        _attendre(etat, "question", reprendre=True, agent=gardien.NOM, cible=None, questions=[{
            "texte": f"Vos notes disent : « {ligne.partition(' ')[2]} » {QUESTION_RETOUR} {nom.capitalize()} ?",
            "options": [*OPTIONS_CONFLIT, SEULEMENT_CITE]}])
        return "Le gardien demande au MJ : sa demande cite un élément sorti de l'histoire."
    try:
        _boucle_self_critique(etat, nature, cible, consigne)
    except (llm.BudgetDepasse, ErreurAgent) as erreur:
        # il ne se passera plus rien d'utile : le MJ voit la dernière version, avec ce qui lui manque
        if etat.creation["brouillon"] is None:
            etat.creation = None
            raise
        traces.tracer(superviseur.NOM, "INFO", f"Boucle interrompue ({erreur}) : la dernière version part au MJ.")
    if etat.statut == "attente_mj":
        return "Le gardien demande au MJ : sa demande contredit ses notes."
    creation, etat.creation = etat.creation, None
    avis = creation["avis"] or _avis_sans_gardien(etat, creation["brouillon"])
    creation["brouillon"]["consigne"] = consigne
    return _proposer(etat, cle, creation["brouillon"], creation["essais"], avis)


def _avis_sans_gardien(etat, brouillon):
    """Le gardien n'a pas pu juger (réponse illisible, budget atteint) : le contrôle en code reste fait."""
    souhaits = " ".join([etat.demande, *echanges_en_texte(etat.echanges)])
    problemes, calcul, avertissements = gardien.controle_code(etat.campagne, brouillon, souhaits,
                                                                   retour_decide(etat.campagne, etat.demande, etat.echanges)[0])
    return {"problemes": problemes, "difficulte": calcul, "avertissements": avertissements + [
        "Cette version n'a pas été vérifiée par le gardien : relisez-la avec attention."]}


def _boucle_self_critique(etat, nature, cible, consigne):
    """Créateur puis gardien, MAX_ESSAIS fois au plus. Chaque étape payée est enregistrée dans etat.creation."""
    creation = etat.creation
    deja_valide = [f"{p['titre']} : {p['contenu']}" for p in etat.propositions if p["statut"] in ("validee", "modifiee")]
    while True:
        if creation["brouillon"] is None or creation["avis"]:
            nouveau = createur.creer(etat.campagne, nature, cible, consigne, etat.demande, etat.echanges,
                                     creation["precedent"], deja_valide)
            creation.update(brouillon=nouveau, avis=None)
            etat.enregistrer()
        brouillon = creation["brouillon"]
        remarques = [f"{p['explication']} {p['correction']}" for e in creation["essais"] for p in e["problemes"]]
        avis = gardien.verifier(etat.campagne, brouillon, cible, etat.demande, etat.echanges, deja_valide, remarques)
        numero = len(creation["essais"]) + 1
        creation["essais"].append({"numero": numero, "titre": brouillon["titre"], "contenu": brouillon["contenu"],
                                   "verification": avis["verification"], "verdict": avis["verdict"],
                                   "problemes": avis["problemes"]})
        creation["avis"] = avis
        creation["precedent"] = {"titre": brouillon["titre"], "contenu": brouillon["contenu"],
                                 "reproches": [f"{p['explication']} {p['correction']}".strip() for p in avis["problemes"]]}
        etat.enregistrer()
        if avis["verdict"] == "accepte":
            return
        traces.tracer(gardien.NOM, "INFO", f"Essai {numero} sur {MAX_ESSAIS} refusé : "
                                           + " ; ".join(p["explication"] for p in avis["problemes"]))
        if numero >= MAX_ESSAIS:
            return
        conflit = next((p for p in avis["problemes"] if p.get("vient_de_la_demande")), None)
        if conflit and not creation["question_posee"]:
            # le créateur ne peut pas résoudre un conflit entre le MJ et ses propres notes : le MJ tranche
            creation["question_posee"] = True
            _attendre(etat, "question", reprendre=True, agent=gardien.NOM, cible=None, questions=[{
                "texte": f"Votre demande contredit vos notes. {conflit['explication']} Que voulez-vous faire ?",
                "options": OPTIONS_CONFLIT}])
            return


def _corriger(etat, arguments):
    if not str(arguments.get("cible") or "").strip():  # le MJ a signalé l'erreur lui-même : le sujet devient une zone
        sujet = str(arguments.get("sujet") or "").strip()
        if not sujet:
            raise ActionRefusee("Donner la cible, ou le sujet de la contradiction.")
        etat.ajouter_zones([{"type": "contradiction", "titre": sujet, "resume": f"Signalé par le MJ : {etat.demande}",
                             "sources": [], "priorite": "haute", "contraintes": [], "question_mj": None}])
        arguments["cible"] = etat.zones[-1]["id"]
    cible = _cible_ouverte(etat, arguments["cible"])
    if cible.get("type") != "contradiction":
        raise ActionRefusee(f"{cible['id']} n'est pas une contradiction : utiliser creer.")
    if "precision_mj" not in cible:  # le gardien ne choisit jamais lui-même la bonne version
        question = cible.get("question_mj") or f"{cible['titre']} : quelle version est la bonne ?"
        _attendre(etat, "question", reprendre=True, agent=gardien.NOM, questions=[_question(question)], cible=cible["id"])
        return f"Le gardien demande au MJ de trancher {cible['id']}."
    if not cible["precision_mj"]:
        cible["statut"] = "abandonnee"
        return f"Le MJ n'a pas tranché {cible['id']} : rien n'est corrigé."
    refusees = [p for p in etat.propositions if p["cible"] == cible["id"]]
    if len(refusees) >= MAX_PROPOSITIONS_PAR_SUJET:
        raise ActionRefusee("Trop de corrections refusées sur ce sujet : passer à autre chose.")
    precision = cible["precision_mj"] + "".join(f"\nCorrection refusée par le MJ : {p['raison_mj']}" for p in refusees)
    premiere, *suite = gardien.corriger(etat.campagne, cible, precision)
    etat.corrections_en_file = [{"cible": cible["id"], "brouillon": b} for b in suite]
    return _proposer(etat, cible["id"], premiere, [], None)


def _proposer(etat, cible, brouillon, essais, avis):
    """Toute création ou correction finit ici : elle attend le MJ, quoi que dise l'orchestrateur."""
    proposition = etat.ajouter_proposition({
        "cible": cible, **brouillon, "difficulte": avis and avis["difficulte"],
        "avertissements": brouillon.pop("avertissements", []) + (avis["avertissements"] if avis else []),
        "essais": essais, "problemes_restants": avis["problemes"] if avis else [],
        "statut": "attente_mj", "decision_mj": None, "raison_mj": None})
    _attendre(etat, "validation", proposition_id=proposition["id"])
    return f"{proposition['id']} « {proposition['titre']} » attend la validation du MJ."


def _questionner_mj(etat, arguments):
    question = str(arguments.get("question") or "").strip()
    if not question:
        raise ActionRefusee("La question est vide.")
    if any(e["question"] == question for e in etat.echanges):
        raise ActionRefusee("Cette question a déjà été posée.")
    _attendre(etat, "question", agent=superviseur.NOM, questions=[_question(question)], cible=None)
    return "Question posée au MJ."


def _faire_choisir_mj(etat, arguments):
    if etat.choix_mj is not None:
        raise ActionRefusee(f"Le MJ a déjà choisi : {', '.join(etat.choix_mj) or 'rien'}.")
    demandees = arguments.get("cibles") or ""
    demandees = demandees if isinstance(demandees, list) else str(demandees).split(",")
    cibles = [_cible_ouverte(etat, i) for i in dict.fromkeys(str(d).strip().upper() for d in demandees) if i]
    if not cibles:
        raise ActionRefusee("Aucune cible donnée.")
    _attendre(etat, "choix", question="Que voulez-vous préparer ?", options=[
        {"id": c["id"], "titre": c["titre"], "resume": c.get("resume", ""), "priorite": c.get("priorite")} for c in cibles])
    return "Choix demandé au MJ."


def _terminer(etat, arguments):
    etat.statut = "termine"
    titres = {x["id"]: x["titre"] for x in etat.zones + etat.predictions + etat.propositions}
    # le MJ ne connaît pas les identifiants : « P2 » devient le titre
    bilan = re.sub(r"\b[ZJP]\d+\b", lambda m: f"« {titres[m[0]]} »" if m[0] in titres else m[0], str(arguments.get("bilan") or ""))
    etat.message = bilan.strip() or "Préparation terminée."
    traces.reponse(superviseur.NOM, etat.message)
    return "Préparation terminée."


ACTIONS = {
    "analyser_monde": _analyser_monde,
    "analyser_joueurs": _analyser_joueurs,
    "creer": _creer,
    "corriger_contradiction": _corriger,
    "questionner_mj": _questionner_mj,
    "faire_choisir_mj": _faire_choisir_mj,
    "terminer": _terminer,
}


# --- Les réponses du MJ --------------------------------------------------------------------------

def repondre(etat, reponse):
    """Enregistre la réponse du MJ à etat.attente. Ne fait aucun appel au modèle : appeler avancer() ensuite."""
    if etat.statut != "attente_mj" or not etat.attente:
        raise ReponseInvalide("Cette préparation n'attend pas de réponse.")
    if not isinstance(reponse, dict):
        raise ReponseInvalide("Réponse illisible.")
    espace_mj.ouvrir(etat.campagne)
    traitements = {"question": _repondre_question, "choix": _repondre_choix, "validation": _repondre_validation}
    etat.dernier_resultat = traitements[etat.attente["type"]](etat, reponse)
    etat.attente, etat.statut = None, "en_cours"
    etat.enregistrer()
    return etat


def _repondre_question(etat, reponse):
    questions, reponses = etat.attente["questions"], reponse.get("reponses")
    if not isinstance(reponses, list) or len(reponses) != len(questions):
        raise ReponseInvalide(f"Il faut une réponse (vide si besoin) pour chacune des {len(questions)} questions.")
    reponses = [str(r or "").strip() for r in reponses]
    for question, texte in zip(questions, reponses):
        etat.echanges.append({"agent": etat.attente["agent"], "question": question["texte"], "reponse": texte})
        traces.tracer(MJ, "HUMAIN", f"{question['texte']} Réponse : {texte or '(sans réponse)'}")
    if etat.attente.get("cible"):
        etat.cible(etat.attente["cible"])["precision_mj"] = reponses[0]
    return "Le MJ a répondu."


def _repondre_choix(etat, reponse):
    proposees = [o["id"] for o in etat.attente["options"]]
    choix = reponse.get("choix")
    if not isinstance(choix, list) or any(c not in proposees for c in choix):
        raise ReponseInvalide(f"Choix possibles : {', '.join(proposees)}.")
    etat.choix_mj = list(choix)
    traces.tracer(MJ, "HUMAIN", f"À préparer : {', '.join(choix) or 'rien'}")
    return f"Le MJ a choisi : {', '.join(choix) or 'rien'}."


def _repondre_validation(etat, reponse):
    proposition = etat.proposition(etat.attente["proposition_id"])
    decision = reponse.get("decision")
    if decision == "refuser":
        raison = str(reponse.get("raison") or "").strip()
        if not raison:
            raise ReponseInvalide("Dites pourquoi vous refusez : la raison sert au prochain essai.")
        etat.corrections_en_file = []
        espace_mj.retenir_refus(etat.campagne, proposition["nature"], proposition["titre"], raison)
        proposition.update(statut="refusee", decision_mj="refuser", raison_mj=raison)
        traces.tracer(MJ, "HUMAIN", f"Refusé : {proposition['titre']}. Raison : {raison}")
        return f"Le MJ a refusé {proposition['id']}. Raison : {raison}"

    if decision not in ("valider", "modifier"):
        raise ReponseInvalide("Décision attendue : valider, modifier ou refuser.")
    contenu = proposition["contenu"]
    if decision == "modifier":
        contenu = str(reponse.get("contenu") or "").strip()
        if not contenu:
            raise ReponseInvalide("Le texte modifié est vide.")
    texte = contenu
    if proposition["nature"] != "correction":
        niveau = "##" if proposition["mode"] == "ajouter" else "#"
        texte = f"{niveau} {proposition['titre']}\n\n{contenu}"
    try:
        espace_mj.ecrire(etat.campagne, proposition["fichier"], proposition["mode"], texte,
                         ancien=proposition.get("ancien"), origine=f"{etat.id}/{proposition['id']}")
    except espace_mj.EcritureRefusee as erreur:
        raise ReponseInvalide(f"Écriture impossible : {erreur}") from None
    proposition.update(contenu=contenu, statut="validee" if decision == "valider" else "modifiee", decision_mj=decision)
    if proposition["cible"]:
        etat.cible(proposition["cible"])["statut"] = "traitee"
    traces.tracer(MJ, "HUMAIN", f"{'Validé' if decision == 'valider' else 'Modifié puis validé'} : "
                                f"{proposition['titre']}, écrit dans {proposition['fichier']}")
    return (f"Le MJ a validé {proposition['id']} « {proposition['titre']} », écrite dans ses notes. "
            "Si sa demande est satisfaite, terminer.")


# --- Bilan ---------------------------------------------------------------------------------------

def bilan(etat):
    """Ce que la préparation a produit, lu dans l'état (pas dans le texte du modèle)."""
    return {
        "resume": etat.message,
        "ecrits": [{"titre": p["titre"], "fichier": p["fichier"]} for p in etat.propositions
                   if p["statut"] in ("validee", "modifiee")],
        "refusees": [{"titre": p["titre"], "raison": p["raison_mj"]} for p in etat.propositions if p["statut"] == "refusee"],
        "non_traitees": [c["titre"] for c in etat.zones + etat.predictions if c["statut"] == "ouverte"],
    }
