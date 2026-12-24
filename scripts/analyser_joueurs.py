"""
Lance l'analyste des joueurs dans le terminal : il pose ses questions, on répond, il prédit.

Lancer (depuis la racine du dépôt, .venv activé) :
    python scripts/analyser_joueurs.py brumeval
    python scripts/analyser_joueurs.py brumeval --demande "je veux une séance calme"
    python scripts/analyser_joueurs.py brumeval --reponse "Liss sera absente"   # sans clavier : 1re réponse fixée
    python scripts/analyser_joueurs.py brumeval --passer                        # le MJ ne répond à rien
    python scripts/analyser_joueurs.py brumeval --passer --mesurer              # score des prédictions

Règle du projet : hautecrete ne sert JAMAIS à régler le prompt, seulement à la mesure finale.
Le résultat est enregistré dans sorties/<campagne>/analyse_joueurs_<date>.json (hors Git).
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))  # pour importer common/, agents/, outils/

from agents.analyste_joueurs import NOM, analyser
from agents.reponse_json import ErreurAnalyse
from common import traces
from common.llm import ErreurLLM, consommation, nouvelle_demande
from evaluation.mesure_predictions import mesurer_predictions
from outils import reglages_llm

TOURS_QUESTIONS_MAX = 2  # comme l'orchestrateur


def discuter(campagne, demande=None, repondre=lambda question: ""):
    """Toute la discussion, comme le fait l'orchestrateur. repondre(question) -> texte du MJ."""
    echanges, resultat = [], analyser(campagne, demande)
    for _ in range(TOURS_QUESTIONS_MAX):
        if not resultat["questions"]:
            break
        echanges += [{"question": q["texte"], "reponse": repondre(q)} for q in resultat["questions"]]
        resultat = analyser(campagne, demande, echanges)
    return {"campagne": campagne, "demande": demande, "echanges": echanges, **resultat}


def au_clavier(question):
    options = f" [{' / '.join(question['options'])}]" if question["options"] else ""
    return input(f"\n{NOM} : {question['texte']}{options}\nVous : ")


def reponses_fixes(textes):
    """Donne les textes dans l'ordre, puis plus rien."""
    restantes = list(textes)
    return lambda question: restantes.pop(0) if restantes else ""


def afficher(resultat):
    for echange in resultat["echanges"]:
        traces.encadre(echange["reponse"] or "(pas de réponse)", f"Question : {echange['question']}", "yellow")
    for p in resultat["predictions"]:
        lignes = [f"Joueurs : {', '.join(p['joueurs'])}   Priorité : {p['priorite']}   Cible : {p['cible']}"
                  f" ({'déjà' if p['fiche_mj'] else 'pas'} de fiche dans les notes du MJ)", p["resume"]]
        lignes += [f"Source : {s['fichier']} : « {s['extrait']} »" for s in p["sources"]]
        lignes += [f"À respecter : {c}" for c in p["contraintes"]]
        traces.encadre("\n".join(lignes), p["titre"], "cyan")
    for r in resultat["rejetees"]:
        traces.encadre("\n".join(r["problemes"]), f"Rejetée par le code : {r['prediction'].get('titre')}", "red")
    for texte in resultat["avertissements"]:
        traces.encadre(texte, "Avertissement", "yellow")
    for a in resultat["alertes"]:
        traces.encadre(a["texte"], f"Alerte ({a['origine']}) {a['fichier'] or ''}", "red")


def main():
    parser = argparse.ArgumentParser(description="Analyste des joueurs : ce que les joueurs vont tenter.")
    parser.add_argument("campagne", help="nom du dossier dans donnees/campagnes, ex. brumeval")
    parser.add_argument("--demande", help="demande libre du MJ (facultatif)")
    parser.add_argument("--reponse", action="append", help="réponse du MJ (répétable, dans l'ordre des questions)")
    parser.add_argument("--passer", action="store_true", help="ne répondre à aucune question")
    parser.add_argument("--mesurer", action="store_true", help="comparer aux projets attendus")
    args = parser.parse_args()
    reglages_llm.appliquer()

    nouvelle_demande()
    traces.titre(f"{NOM} : campagne {args.campagne}")
    repondre = reponses_fixes(args.reponse or []) if (args.reponse or args.passer) else au_clavier
    try:
        resultat = discuter(args.campagne, args.demande, repondre)
    except (ErreurAnalyse, ErreurLLM) as erreur:
        traces.encadre(str(erreur), "Analyse échouée : rien n'est enregistré", "red")
        reglages_llm.resume_couts()
        sys.exit(1)
    resultat["consommation"] = consommation()
    afficher(resultat)
    if args.mesurer:
        resultat["mesure"] = m = mesurer_predictions(args.campagne, resultat["predictions"])
        traces.encadre(f"Projets attendus prédits : {m['trouvees']} / {m['total']}\n"
                       f"Manqués : {', '.join(m['manquees']) or 'aucun'}\n"
                       f"Hors liste, à relire : {', '.join(m['a_relire']) or 'aucune'}", "Mesure", "magenta")
    dossier = RACINE / "sorties" / args.campagne
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"analyse_joueurs_{datetime.now():%Y%m%d_%H%M%S}.json"
    fichier.write_text(json.dumps(resultat, ensure_ascii=False, indent=2), encoding="utf-8")
    traces.titre(f"{len(resultat['predictions'])} prédictions retenues, {len(resultat['rejetees'])} rejetées par le code")
    print(f"Résultat enregistré : {fichier.relative_to(RACINE)}")
    reglages_llm.resume_couts()


if __name__ == "__main__":
    main()
