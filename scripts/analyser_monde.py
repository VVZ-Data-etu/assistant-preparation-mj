"""
Lance l'analyste du monde sur une campagne et affiche ses zones d'ombre.

Lancer (depuis la racine du dépôt, .venv activé) :
    python scripts/analyser_monde.py brumeval
    python scripts/analyser_monde.py brumeval --demande "les joueurs vont sûrement aller dans la forêt"

Le résultat est enregistré dans sorties/<campagne>/analyse_monde_<date>.json (hors Git) :
c'est l'état partagé que liront ensuite le créateur et le gardien.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))  # pour importer common/, agents/, outils/

from agents.analyste_monde import NOM, ErreurAnalyse, analyser
from common import traces
from outils import reglages_llm
from common.llm import ErreurLLM, consommation, nouvelle_demande

ICONES = {"haute": "!!!", "moyenne": "!! ", "basse": "!  "}


def enregistrer(resultat):
    dossier = RACINE / "sorties" / resultat["campagne"]
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"analyse_monde_{datetime.now():%Y%m%d_%H%M%S}.json"
    fichier.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    return fichier


def afficher(resultat):
    for zone in resultat["zones"]:
        lignes = [f"Type : {zone.get('type')}   Priorité : {zone.get('priorite')}",
                  f"Ce qui manque : {zone.get('resume')}"]
        if zone.get("enjeu"):
            lignes.append(f"Enjeu : {zone['enjeu']}")
        lignes += [f"Source : {s['fichier']} : « {s['extrait']} »" for s in zone["sources"]]
        if zone.get("contraintes"):
            lignes.append("À respecter : " + " ; ".join(zone["contraintes"]))
        if zone.get("question_mj"):
            lignes.append(f"Question au MJ : {zone['question_mj']}")
        icone = ICONES.get(zone.get("priorite"), "   ")
        traces.encadre("\n".join(lignes), f"{icone} {zone.get('titre')}", "cyan")
    if resultat.get("lectures_coupees"):
        traces.encadre("L'agent n'a pas tout lu (limite de taille) : " + ", ".join(resultat["lectures_coupees"])
                       + "\nUne note coupée peut être prise à tort pour une fiche manquante.",
                       "Attention : lecture coupée", "red")
    if resultat.get("noms_non_retenus"):
        traces.encadre("\n".join(resultat["noms_non_retenus"]),
                       "Noms sans fiche écartés par l'agent (à juger par le MJ)", "yellow")
    for rejet in resultat["rejetees"]:
        traces.encadre("\n".join(rejet["problemes"]), f"Rejetée par le code : {rejet['zone'].get('titre')}", "red")


def main():
    parser = argparse.ArgumentParser(description="Analyste du monde : zones d'ombre d'une campagne.")
    parser.add_argument("campagne", help="nom du dossier dans donnees/campagnes, ex. brumeval")
    parser.add_argument("--demande", help="demande libre du MJ (facultatif)")
    args = parser.parse_args()
    reglages_llm.appliquer()  # attentes plus longues après une erreur 429 (limite par minute de Groq)

    nouvelle_demande()
    traces.titre(f"{NOM} : campagne {args.campagne}")
    try:
        resultat = analyser(args.campagne, args.demande)
    except (ErreurAnalyse, ErreurLLM) as erreur:
        traces.encadre(str(erreur), "Analyse échouée : rien n'est enregistré", "red")
        reglages_llm.resume_couts()
        sys.exit(1)
    resultat["consommation"] = consommation()
    afficher(resultat)
    fichier = enregistrer(resultat)
    traces.titre(f"{len(resultat['zones'])} zones retenues, {len(resultat['rejetees'])} rejetées par le code")
    print(f"Résultat enregistré : {fichier.relative_to(RACINE)}")
    reglages_llm.resume_couts()


if __name__ == "__main__":
    main()
