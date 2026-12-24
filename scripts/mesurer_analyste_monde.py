"""
Mesure l'analyste du monde : combien de zones cachées il trouve, combien de faux positifs.

Lancer (depuis la racine du dépôt, .venv activé) :
    python scripts/mesurer_analyste_monde.py brumeval              # relit la dernière analyse enregistrée
    python scripts/mesurer_analyste_monde.py brumeval --relancer   # lance d'abord une nouvelle analyse
    python scripts/mesurer_analyste_monde.py brumeval --relancer --fois 3   # 3 analyses, moyenne

Règle du projet : hautecrete ne sert JAMAIS à régler le prompt, seulement à la mesure finale.
Le rapport est enregistré à côté de l'analyse (sorties/<campagne>/mesure_<date>.json).
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from rich.table import Table

from common import traces
from outils import reglages_llm
from common.llm import ErreurLLM, consommation, nouvelle_demande, resume_couts
from evaluation.mesure_zones import mesurer

COULEURS = {"trouvée": "green", "doublon": "yellow", "mineure": "white", "fausse piste": "red", "non reconnue": "red"}


def derniere_analyse(campagne):
    fichiers = sorted((RACINE / "sorties" / campagne).glob("analyse_monde_*.json"))
    if not fichiers:
        sys.exit(f"Aucune analyse enregistrée pour {campagne}. Lancez avec --relancer.")
    return json.loads(fichiers[-1].read_text(encoding="utf-8"))


def afficher(mesure, conso):
    tableau = Table(title=f"Zones de l'agent ({mesure['campagne']})")
    for colonne in ["Zone trouvée par l'agent", "Verdict", "Zone attendue"]:
        tableau.add_column(colonne)
    for d in mesure["detail"]:
        verdict = d["verdict"] + ("" if d.get("meme_type", True) else " (autre type)")
        tableau.add_row(str(d["zone"]), f"[{COULEURS[d['verdict']]}]{verdict}", d["attendue"])
    traces.console.print(tableau)
    lignes = [f"Trouvées : {mesure['trouvees']} / {mesure['total']}",
              f"Faux positifs : {mesure['faux_positifs']} (dont fausses pistes : {mesure['fausses_pistes_signalees']})",
              f"Doublons : {mesure['doublons']}",
              f"Manquées : {', '.join(mesure['manquees']) or 'aucune'}"]
    if conso:
        lignes.append(f"Coût de l'analyse : {conso.get('appels')} appels, {conso.get('tokens')} tokens")
    traces.encadre("\n".join(lignes), "Mesure (automatique : relire les « non reconnue »)", "magenta")


def main():
    parser = argparse.ArgumentParser(description="Mesure de l'analyste du monde.")
    parser.add_argument("campagne")
    parser.add_argument("--relancer", action="store_true", help="lancer une nouvelle analyse avant de mesurer")
    parser.add_argument("--fois", type=int, default=1, help="nombre d'analyses (avec --relancer)")
    args = parser.parse_args()
    reglages_llm.appliquer()  # attentes plus longues après une erreur 429 (limite par minute de Groq)

    if args.campagne == "hautecrete":
        traces.encadre("Hautecrête = mesure finale. Ne modifiez pas le prompt d'après ce résultat.",
                       "Attention", "yellow")

    mesures = []
    for _ in range(args.fois if args.relancer else 1):
        if args.relancer:
            from agents.analyste_monde import ErreurAnalyse, analyser
            from scripts.analyser_monde import enregistrer
            nouvelle_demande()
            try:
                analyse = analyser(args.campagne)
            except (ErreurAnalyse, ErreurLLM) as erreur:
                traces.encadre(str(erreur), "Analyse échouée (comptée à part, pas comme 0 zone)", "red")
                mesures.append({"campagne": args.campagne, "echec": str(erreur), "conso": consommation()})
                continue
            analyse["consommation"] = consommation()
            enregistrer(analyse)
        else:
            analyse = derniere_analyse(args.campagne)
        mesure = mesurer(args.campagne, analyse["zones"])
        mesure["rejetees_par_le_code"] = len(analyse.get("rejetees", []))
        mesure["lectures_coupees"] = analyse.get("lectures_coupees", [])
        afficher(mesure, analyse.get("consommation"))
        mesures.append(mesure)

    reussies = [m for m in mesures if "echec" not in m]
    if len(mesures) > 1 and reussies:
        moyenne = sum(m["trouvees"] for m in reussies) / len(reussies)
        faux = sum(m["faux_positifs"] for m in reussies) / len(reussies)
        traces.encadre(f"Sur {len(reussies)} analyses réussies ({len(mesures) - len(reussies)} échouées) : "
                       f"{moyenne:.1f} / {reussies[0]['total']} trouvées en moyenne, "
                       f"{faux:.1f} faux positifs en moyenne", "Moyenne", "magenta")

    fichier = RACINE / "sorties" / args.campagne / f"mesure_{datetime.now():%Y%m%d_%H%M%S}.json"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(json.dumps(mesures, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rapport enregistré : {fichier.relative_to(RACINE)}")
    if args.relancer:
        resume_couts()


if __name__ == "__main__":
    main()
