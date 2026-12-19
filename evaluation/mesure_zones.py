"""
Mesure de l'analyste du monde contre les zones cachées volontairement dans une campagne.

Lit donnees/campagnes/<campagne>/_mesure.json (mots-clés tirés de _solution.md). Ce fichier
n'est JAMAIS donné aux agents : seul ce code de mesure le lit.

Règle de correspondance (automatique, donc à relire à la main dans le rapport) :
- une zone trouvée correspond à une zone attendue si l'un des groupes de mots-clés de celle-ci
  apparaît (tous les mots du groupe, mots entiers, pluriel accepté) dans son titre, son résumé
  ou ses extraits ;
- si plusieurs zones attendues correspondent, on préfère celle du même type, puis celle qui a
  le plus de groupes trouvés ; chaque zone trouvée compte pour une seule zone attendue ;
- sinon, on regarde seulement son titre et son résumé (un extrait cite souvent un autre élément
  de la même ligne) : zone mineure = neutre ; fausse piste = faux positif certain ; rien :
  « non reconnue », comptée comme faux positif probable, à vérifier.
"""

import json
import re

from outils.campagne import dossier_campagne, normaliser


def charger_attendu(campagne):
    return json.loads((dossier_campagne(campagne) / "_mesure.json").read_text(encoding="utf-8"))


def _texte_zone(zone, avec_extraits=True):
    morceaux = [zone.get("titre", ""), zone.get("resume", "")]
    if avec_extraits:
        morceaux += [s.get("extrait", "") for s in zone.get("sources", []) if isinstance(s, dict)]
    return normaliser(" ".join(str(m) for m in morceaux))


def _groupes_trouves(texte, groupes):
    def present(mot):
        return re.search(rf"(?<![a-z0-9]){re.escape(normaliser(mot))}(s|x)?(?![a-z0-9])", texte) is not None
    return sum(1 for groupe in groupes if all(present(m) for m in groupe))


def mesurer(campagne, zones):
    attendu = charger_attendu(campagne)
    trouvees = {}          # id attendu -> zone trouvée
    detail = []            # une ligne par zone de l'agent
    for zone in zones:
        texte = _texte_zone(zone)
        sujet = _texte_zone(zone, avec_extraits=False)  # fausses pistes et mineures : le sujet seulement
        candidates = []
        for att in attendu["zones"]:
            n = _groupes_trouves(texte, att["mots"])
            if n:
                candidates.append(((att["type"] == zone.get("type"), n), att))
        candidates.sort(key=lambda c: c[0], reverse=True)
        libres = [att for _, att in candidates if att["id"] not in trouvees]
        if libres:
            att = libres[0]
            trouvees[att["id"]] = zone
            detail.append({"zone": zone.get("titre"), "verdict": "trouvée", "attendue": f"#{att['id']} {att['titre']}",
                           "meme_type": att["type"] == zone.get("type")})
        elif candidates:
            detail.append({"zone": zone.get("titre"), "verdict": "doublon",
                           "attendue": f"#{candidates[0][1]['id']} {candidates[0][1]['titre']}"})
        elif any(_groupes_trouves(sujet, m["mots"]) for m in attendu["mineures"]):
            detail.append({"zone": zone.get("titre"), "verdict": "mineure", "attendue": ""})
        elif any(_groupes_trouves(sujet, fp["mots"]) for fp in attendu["fausses_pistes"]):
            fp = next(fp for fp in attendu["fausses_pistes"] if _groupes_trouves(sujet, fp["mots"]))
            detail.append({"zone": zone.get("titre"), "verdict": "fausse piste", "attendue": fp["titre"]})
        else:
            detail.append({"zone": zone.get("titre"), "verdict": "non reconnue", "attendue": ""})

    total = len(attendu["zones"])
    faux = sum(1 for d in detail if d["verdict"] in ("fausse piste", "non reconnue"))
    manquees = [f"#{a['id']} {a['titre']}" for a in attendu["zones"] if a["id"] not in trouvees]
    return {
        "campagne": campagne,
        "trouvees": len(trouvees), "total": total,
        "rappel": round(len(trouvees) / total, 2) if total else None,
        "faux_positifs": faux,
        "fausses_pistes_signalees": sum(1 for d in detail if d["verdict"] == "fausse piste"),
        "doublons": sum(1 for d in detail if d["verdict"] == "doublon"),
        "manquees": manquees,
        "detail": detail,
    }
