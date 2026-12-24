"""
Lance une préparation complète dans le terminal, pour tester et mesurer sans l'interface.

    python scripts/preparer_seance.py brumeval "Les joueurs vont sûrement aller dans la forêt"
    python scripts/preparer_seance.py brumeval "..." --reponses "refuser:moins de combat" valider
    python scripts/preparer_seance.py brumeval "..." --depart     # remet d'abord les notes à leur état de départ

Sans --reponses, le MJ répond au clavier : valider ; refuser:raison ; modifier:texte ; Z1,Z3 (choix) ; un
texte libre (question ; plusieurs réponses séparées par |).
Avec --reponses, chaque pause prend la première réponse de son type : « choix:Z1,Z3 », « question:texte »,
ou une validation. Sans réponse prévue : la 1re zone est choisie, la question reste vide, et une
proposition reste en attente (fin du script).

À la fin : décisions, propositions, et appels, tokens et durée par agent.
"""

import argparse
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from common import llm, traces
from orchestrateur import preparation
from outils import espace_mj, reglages_llm


def montrer(etat):
    attente = etat.attente
    if attente["type"] == "question":
        traces.encadre("\n".join(f"{q['texte']} {q['options'] or ''}" for q in attente["questions"]),
                       f"{attente['agent']} demande", "yellow")
    elif attente["type"] == "choix":
        traces.encadre("\n".join(f"{o['id']} {o['titre']} : {o['resume']}" for o in attente["options"]),
                       attente["question"], "yellow")
    else:
        p = etat.proposition(attente["proposition_id"])
        lignes = [f"Fichier : {p['fichier']} ({p['mode']})", "", p["contenu"], "", f"Pourquoi : {p['justification']}"]
        if p.get("ancien"):
            lignes.insert(1, f"Remplace : {p['ancien']}")
        if p["monstres"]:
            lignes.append(f"Monstres : {p['monstres']}  Difficulté : {(p['difficulte'] or {}).get('difficulte', 'non calculée')}")
        lignes += [f"Essai {e['numero']} : {e['verification']}, {e['verdict']}" for e in p["essais"]]
        lignes += [f"PROBLÈME RESTANT : {x['explication']}" for x in p["problemes_restants"]] + p["avertissements"]
        traces.encadre("\n".join(lignes), f"{p['id']} {p['nature']} : {p['titre']}", "yellow")


def suivante(attente, reponses):
    """La première réponse prévue pour ce type de pause ; None s'il faut s'arrêter."""
    prefixe = {"choix": "choix:", "question": "question:"}.get(attente["type"])
    for i, texte in enumerate(reponses):
        if texte.startswith(prefixe) if prefixe else not texte.startswith(("choix:", "question:")):
            return reponses.pop(i)[len(prefixe or ""):]
    return {"choix": attente.get("options", [{}])[0].get("id"), "question": ""}.get(attente["type"])


def en_reponse(attente, texte):
    if attente["type"] == "question":
        nombre = len(attente["questions"])
        return {"reponses": ([r.strip() for r in texte.split("|")] + [""] * nombre)[:nombre]}
    if attente["type"] == "choix":
        return {"choix": [c.strip().upper() for c in texte.split(",") if c.strip()]}
    decision, _, suite = texte.partition(":")
    return {"decision": decision.strip(), "raison": suite.strip(), "contenu": suite.strip()}


def mesures(etat, duree_totale):
    par_agent = {}
    for e in llm.lire_traces():
        if e["demande"] == etat.id and "erreur" not in e:
            m = par_agent.setdefault(e["agent"], [0, 0, 0, 0.0])
            m[0] += 1
            m[1] += e["prompt_tokens"]
            m[2] += e["completion_tokens"]
            m[3] += e["duree_s"]
    print(f"\nPréparation {etat.id} : {etat.statut}. {etat.message}")
    for agent, (appels, entree, sortie, duree) in par_agent.items():
        print(f"  {agent:<22} {appels:>3} appels  {entree:>6} entrée  {sortie:>6} sortie  {duree:>6.1f} s")
    print(f"  TOTAL {etat.consommation}, {duree_totale:.0f} s attentes 429 comprises")
    print("Décisions : " + " -> ".join(d["outil"] + (" (refusée)" if d["refusee"] else "") for d in etat.decisions))
    print("Bilan :", preparation.bilan(etat))
    reglages_llm.resume_couts()


def main():
    parser = argparse.ArgumentParser(description="Une préparation complète dans le terminal.")
    parser.add_argument("campagne")
    parser.add_argument("demande")
    parser.add_argument("--reponses", nargs="*", help="réponses du MJ jouées dans l'ordre")
    parser.add_argument("--depart", action="store_true", help="remet d'abord les notes à leur état de départ")
    args = parser.parse_args()
    if args.depart:
        espace_mj.reinitialiser(args.campagne)

    debut = time.time()
    etat = preparation.avancer(preparation.demarrer(args.campagne, args.demande))
    reponses = list(args.reponses) if args.reponses is not None else None
    while etat.statut == "attente_mj":
        montrer(etat)
        texte = suivante(etat.attente, reponses) if reponses is not None else input("Réponse du MJ : ")
        if texte is None:
            break
        try:
            etat = preparation.avancer(preparation.repondre(etat, en_reponse(etat.attente, texte)))
        except preparation.ReponseInvalide as erreur:
            print(f"Réponse refusée : {erreur}")
    mesures(etat, time.time() - debut)


if __name__ == "__main__":
    main()
