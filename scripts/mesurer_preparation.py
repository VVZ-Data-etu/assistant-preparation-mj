"""
Mesure une préparation complète : appels, tokens, durée et coût par agent, sur plusieurs exécutions.

    python scripts/mesurer_preparation.py                         # 3 exécutions sur brumeval
    python scripts/mesurer_preparation.py --fois 1 --dossier foret    # une de plus dans le même dossier
    python scripts/mesurer_preparation.py --fois 0 --dossier foret    # refait seulement le rapport

Chaque exécution part des notes d'origine, sans analyse réutilisée, dans son propre dossier : les notes
de travail du MJ (espace_mj/) ne sont pas touchées. Le MJ simulé répond toujours pareil : première zone
proposée, première option de chaque question, et il valide chaque proposition.

Résultat dans sorties/mesures/<dossier>/ : rapport.md, et par exécution l'état, les notes et traces.jsonl.
Si le quota journalier est atteint, la série s'arrête ; relancer plus tard avec le même --dossier.
Une exécution arrêtée (quota, budget) est affichée mais ne compte pas dans la moyenne.
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from common import llm
from orchestrateur import etat as module_etat
from orchestrateur import preparation
from outils import espace_mj, reglages_llm

DEMANDE = "Les joueurs vont sûrement aller dans la forêt, prépare-moi quelque chose."
MESURES = RACINE / "sorties" / "mesures"
COLONNES = ("appels", "entree", "sortie", "duree_s")


def reponse_du_mj(attente):
    if attente["type"] == "question":
        return {"reponses": [(q["options"] or [""])[0] for q in attente["questions"]]}
    if attente["type"] == "choix":
        return {"choix": [attente["options"][0]["id"]]}
    return {"decision": "valider"}


def executer(campagne, demande, dossier):
    """Une préparation isolée dans `dossier`. Renvoie sa mesure, aussi enregistrée dans mesure.json."""
    dossier.mkdir(parents=True)
    espace_mj.ESPACE = dossier / "notes"
    module_etat.RACINE_SORTIES = preparation.RACINE_SORTIES = dossier
    llm.FICHIER_TRACES = dossier / "traces.jsonl"

    debut = time.time()
    etat = preparation.avancer(preparation.demarrer(campagne, demande))
    while etat.statut == "attente_mj":
        etat = preparation.avancer(preparation.repondre(etat, reponse_du_mj(etat.attente)))

    agents = {}
    for ligne in llm.JOURNAL:
        if ligne["demande"] == etat.id:
            m = agents.setdefault(ligne["agent"], dict.fromkeys(COLONNES, 0))
            m["appels"] += 1
            m["entree"] += ligne["prompt_tokens"]
            m["sortie"] += ligne["completion_tokens"]
            m["duree_s"] += ligne.get("duree_s", 0)
    mesure = {
        "date": f"{datetime.now():%Y-%m-%d %H:%M}", "modele": llm.MODELE, "campagne": campagne, "demande": demande,
        "preparation": etat.id, "statut": etat.statut, "message": etat.message,
        "duree_totale_s": round(time.time() - debut), "agents": agents,
        "decisions": [d["outil"] + (" (refusée)" if d["refusee"] else "") for d in etat.decisions],
        "propositions": [{"titre": p["titre"], "essais": len(p["essais"]), "statut": p["statut"],
                          "problemes_restants": len(p["problemes_restants"])} for p in etat.propositions],
    }
    (dossier / "mesure.json").write_text(json.dumps(mesure, ensure_ascii=False, indent=2), encoding="utf-8")
    return mesure


def total(agents):
    return {c: sum(m[c] for m in agents.values()) for c in COLONNES}


def tableau(agents, prix):
    """agents : {nom: colonnes}. prix : dollars par million de tokens (entrée, sortie)."""
    lignes = ["| Agent | Appels | Tokens entrée | Tokens sortie | Durée des appels (s) | Coût ($) |",
              "|---|---:|---:|---:|---:|---:|"]
    for nom, m in [*agents.items(), ("**Total**", total(agents))]:
        cout = (m["entree"] * prix[0] + m["sortie"] * prix[1]) / 1_000_000
        lignes.append(f"| {nom} | {m['appels']:.1f} | {m['entree']:.0f} | {m['sortie']:.0f} | {m['duree_s']:.1f} | {cout:.4f} |")
    return lignes


def rapport(mesures, prix):
    completes = [m for m in mesures if m["statut"] == "termine"]
    lignes = ["# Mesures d'une préparation", "",
              f"{len(mesures)} exécutions, dont {len(completes)} terminées. "
              f"Prix : {prix[0]} $ (entrée) et {prix[1]} $ (sortie) par million de tokens.", ""]
    if completes:
        noms = list(dict.fromkeys(nom for m in completes for nom in m["agents"]))
        # un agent non appelé pendant une exécution compte pour 0
        moyenne = {nom: {c: sum(m["agents"].get(nom, {}).get(c, 0) for m in completes) / len(completes)
                         for c in COLONNES} for nom in noms}
        lignes += [f"## Moyenne des {len(completes)} exécutions terminées", "", *tableau(moyenne, prix), "",
                   f"Durée totale moyenne, attentes de Groq comprises : "
                   f"{sum(m['duree_totale_s'] for m in completes) / len(completes):.0f} s", ""]
    for i, m in enumerate(mesures, 1):
        lignes += [f"## Exécution {i} : {m['statut']}", "",
                   f"{m['date']}, {m['modele']}, {m['campagne']}. Demande : « {m['demande']} »", "",
                   *tableau(m["agents"], prix), "",
                   f"- Durée totale : {m['duree_totale_s']} s", f"- Décisions : {', '.join(m['decisions'])}"]
        lignes += [f"- « {p['titre']} » : {p['statut']}, {p['essais']} essai(s), {p['problemes_restants']} problème(s) restant(s)"
                   for p in m["propositions"]]
        lignes += [f"- Message : {m['message']}", ""]
    return "\n".join(lignes)


def main():
    parser = argparse.ArgumentParser(description="Mesure d'une préparation complète, par agent.")
    parser.add_argument("campagne", nargs="?", default="brumeval")
    parser.add_argument("--demande", default=DEMANDE)
    parser.add_argument("--fois", type=int, default=3)
    parser.add_argument("--dossier", default=f"{datetime.now():%Y%m%d_%H%M%S}", help="pour compléter une série")
    parser.add_argument("--prix", type=float, nargs=2, metavar=("ENTREE", "SORTIE"),
                        help="dollars par million de tokens (défaut : ceux du modèle mesuré, outils/reglages_llm.py)")
    args = parser.parse_args()

    serie = MESURES / args.dossier
    faites = len(list(serie.glob("execution_*")))
    for numero in range(faites + 1, faites + args.fois + 1):
        mesure = executer(args.campagne, args.demande, serie / f"execution_{numero}")
        if mesure["statut"] == "arrete":
            print(f"Exécution {numero} arrêtée : {mesure['message']}\nSérie interrompue, à compléter avec --dossier {args.dossier}")
            break

    fichiers = sorted(serie.glob("execution_*/mesure.json"), key=lambda f: int(f.parent.name.split("_")[1]))
    if not fichiers:
        sys.exit("Aucune mesure dans ce dossier.")
    mesures = [json.loads(f.read_text(encoding="utf-8")) for f in fichiers]
    modeles = {m["modele"] for m in mesures}
    if len(modeles) > 1:
        sys.exit(f"Modèles différents dans la même série ({', '.join(sorted(modeles))}) : une série par modèle.")
    prix = args.prix or reglages_llm.PRIX.get(modeles.pop())
    if not prix:
        sys.exit("Prix inconnu pour ce modèle : le donner avec --prix.")
    texte = rapport(mesures, prix)
    (serie / "rapport.md").write_text(texte, encoding="utf-8")
    print(f"\n{texte}\nRapport : {serie / 'rapport.md'}")


if __name__ == "__main__":
    main()
