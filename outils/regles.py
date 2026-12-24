"""
Règles officielles : API publique dnd5eapi.co (SRD 5.1, version 2014) et calcul de difficulté.

L'API est l'outil réel du créateur : il cherche un monstre et ses statistiques au lieu de les
inventer. Chaque réponse est gardée dans sorties/cache_regles/ : une fiche déjà lue reste
disponible si l'API tombe. Une panne ou un monstre inconnu donne un message d'erreur clair.

La difficulté d'une rencontre est une formule fixe, donc du code : seuils d'XP par niveau et
multiplicateur selon le nombre de monstres (Basic Rules 2014, « Building Combat Encounters »,
https://www.dndbeyond.com/sources/dnd/basic-rules-2014/building-combat-encounters).
"""

import difflib
import json
import re
from pathlib import Path

import requests

from common.llm import schema_outil
from outils import campagne as lecture

BASE = "https://www.dnd5eapi.co/api/2014"
DELAI = 10  # secondes
CACHE = Path(__file__).resolve().parent.parent / "sorties" / "cache_regles"
# XP d'un monstre selon son facteur de puissance (même source que les seuils)
XP_PAR_FP = {"0": 10, "1/8": 25, "1/4": 50, "1/2": 100, "1": 200, "2": 450, "3": 700, "4": 1100, "5": 1800,
             "6": 2300, "7": 2900, "8": 3900, "9": 5000, "10": 5900}
FP_EN_NOMBRE = {"1/8": 0.125, "1/4": 0.25, "1/2": 0.5}

# XP par personnage selon son niveau : facile, moyenne, difficile, mortelle
SEUILS = {
    1: (25, 50, 75, 100), 2: (50, 100, 150, 200), 3: (75, 150, 225, 400), 4: (125, 250, 375, 500),
    5: (250, 500, 750, 1100), 6: (300, 600, 900, 1400), 7: (350, 750, 1100, 1700),
    8: (450, 900, 1400, 2100), 9: (550, 1100, 1600, 2400), 10: (600, 1200, 1900, 2800),
    11: (800, 1600, 2400, 3600), 12: (1000, 2000, 3000, 4500), 13: (1100, 2200, 3400, 5100),
    14: (1250, 2500, 3800, 5700), 15: (1400, 2800, 4300, 6400), 16: (1600, 3200, 4800, 7200),
    17: (2000, 3900, 5900, 8800), 18: (2100, 4200, 6300, 9500), 19: (2400, 4900, 7300, 10900),
    20: (2800, 5700, 8500, 12700),
}
NIVEAUX_DIFFICULTE = ("facile", "moyenne", "difficile", "mortelle")
MULTIPLICATEURS = (0.5, 1, 1.5, 2, 2.5, 3, 4, 5)  # les extrêmes servent aux groupes de 6+ ou de moins de 3


class ReglesIndisponibles(Exception):
    """L'API ne répond pas et la réponse n'est pas dans le cache."""


class Introuvable(Exception):
    """L'API répond que l'élément n'existe pas."""


# --- Accès à l'API ---

def _lire_api(chemin, parametres=None):
    nom = re.sub(r"[^a-z0-9]+", "_", f"{chemin} {parametres or ''}".lower()).strip("_")
    cache = CACHE / f"{nom}.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    try:
        reponse = requests.get(f"{BASE}/{chemin}", params=parametres, timeout=DELAI)
        if reponse.status_code == 404:
            raise Introuvable(chemin)
        reponse.raise_for_status()
        donnees = reponse.json()
    except (requests.RequestException, ValueError) as erreur:
        raise ReglesIndisponibles(f"API des règles indisponible ({type(erreur).__name__}).") from None
    CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")
    return donnees


def monstre(index):
    """Statistiques utiles d'un monstre. index : nom anglais avec tirets, ex. dire-wolf."""
    index = re.sub(r"[\s_]+", "-", str(index or "").strip().lower())
    if not re.fullmatch(r"[a-z0-9-]+", index):
        raise Introuvable(index)
    m = _lire_api(f"monsters/{index}")
    return {"index": m["index"], "nom": m["name"], "type": m["type"], "fp": m["challenge_rating"], "xp": m["xp"],
            "pv": m["hit_points"], "ca": m["armor_class"][0]["value"],
            "actions": [a["name"] for a in m.get("actions", [])]}


# --- Difficulté d'une rencontre (code) ---

def niveaux_du_groupe(campagne):
    base = lecture.dossier_campagne(campagne)
    fiches = [c for c in lecture.fichiers_autorises(campagne) if c.endswith("_fiche.json")]
    return [int(json.loads((base / c).read_text(encoding="utf-8")).get("niveau", 1)) for c in fiches]


def _multiplicateur(nombre, taille_groupe):
    rang = 1 + sum(nombre >= palier for palier in (2, 3, 7, 11, 15))
    if taille_groupe < 3:
        rang += 1
    elif taille_groupe >= 6:
        rang -= 1
    return MULTIPLICATEURS[rang]


def monstres_proches(index):
    """Index officiels qui ressemblent à un index inconnu (« needle-blight »), pour aider à le remplacer."""
    try:
        connus = [m["index"] for m in _lire_api("monsters")["results"]]
    except (Introuvable, ReglesIndisponibles):
        return []
    mots = set(index.split("-"))
    meme_mot = [c for c in connus if mots & set(c.split("-"))]
    return list(dict.fromkeys(meme_mot + difflib.get_close_matches(index, connus, n=3, cutoff=0.7)))[:5]


def _nombre_maximum(campagne, xp):
    """Combien de monstres de cette XP au plus sans rendre la rencontre mortelle."""
    niveaux = niveaux_du_groupe(campagne)
    limite = sum(SEUILS[min(max(n, 1), 20)][3] for n in niveaux)
    return max((n for n in range(1, 16) if xp * n * _multiplicateur(n, len(niveaux)) < limite), default=0)


def difficulte(campagne, monstres):
    """monstres : [{"index", "nombre"}]. Lève Introuvable ou ReglesIndisponibles."""
    niveaux = niveaux_du_groupe(campagne)
    xp = sum(monstre(m["index"])["xp"] * m["nombre"] for m in monstres)
    ajuste = int(xp * _multiplicateur(sum(m["nombre"] for m in monstres), len(niveaux)))
    seuils = [sum(SEUILS[min(max(n, 1), 20)][i] for n in niveaux) for i in range(4)]
    atteints = [nom for nom, seuil in zip(NIVEAUX_DIFFICULTE, seuils) if ajuste >= seuil]
    return {"difficulte": atteints[-1] if atteints else "négligeable", "xp": xp, "xp_ajuste": ajuste,
            "seuils": dict(zip(NIVEAUX_DIFFICULTE, seuils)), "niveaux_pj": niveaux}


def lire_monstres(valeur):
    """« wolf:3, dire-wolf:1 » ou [{"index", "nombre"}] -> [{"index", "nombre"}]. ValueError si illisible."""
    if isinstance(valeur, str):
        paires = [p.rpartition(":") if ":" in p else (p, ":", "1") for p in valeur.split(",") if p.strip()]
        valeur = [{"index": index, "nombre": nombre} for index, _, nombre in paires]
    resultat = []
    for m in valeur or []:
        if not isinstance(m, dict) or not m.get("index"):
            raise ValueError(f"monstre illisible : {m!r}")
        nombre = int(m.get("nombre", 1))
        if not 1 <= nombre <= 50:
            raise ValueError(f"nombre de monstres hors limites : {nombre}")
        resultat.append({"index": re.sub(r"[\s_]+", "-", str(m["index"]).strip().lower()), "nombre": nombre})
    return resultat


# --- Outils donnés au créateur ---
# Arguments déclarés facultatifs et en texte, vérifiés ici : même raison que dans outils/campagne.py.

def outils_regles(campagne):
    def protege(fonction):
        def appel(**arguments):
            try:
                return fonction(**arguments)
            except Introuvable as erreur:
                return {"erreur": f"Introuvable dans les règles : {erreur}. Utilise un index donné par monstres_par_puissance."}
            except (ReglesIndisponibles, ValueError) as erreur:
                return {"erreur": str(erreur)}
        return appel

    def monstres_par_puissance(fp=None):
        demandes = [f.strip() for f in str(fp if fp is not None else "").split(",") if f.strip()][:4]
        if not demandes or any(f not in XP_PAR_FP for f in demandes):
            return {"erreur": f"Argument fp manquant ou inconnu. Choix : {', '.join(XP_PAR_FP)}. "
                              "Exemple : monstres_par_puissance(fp=\"1/4, 1, 2\")"}
        resultat = {}
        for f in demandes:
            valeur = FP_EN_NOMBRE.get(f) or int(f)
            liste = _lire_api("monsters", {"challenge_rating": valeur})["results"]
            resultat[f"FP {f}"] = {"xp": XP_PAR_FP[f], "nombre_max_sans_etre_mortel": _nombre_maximum(campagne, XP_PAR_FP[f]),
                                   "index": [m["index"] for m in liste]}
        return resultat

    def fiche_monstre(index=None):
        return monstre(index)

    def calculer_difficulte(monstres=None):
        lus = lire_monstres(monstres)
        if not lus:
            return {"erreur": "Argument manquant. Exemple : calculer_difficulte(monstres=\"wolf:3, dire-wolf:1\")"}
        return difficulte(campagne, lus)

    return [
        (protege(monstres_par_puissance), schema_outil(
            "monstres_par_puissance",
            "Liste les monstres officiels de un à quatre facteurs de puissance (FP), par leur index anglais, avec le "
            "nombre maximum pour ce groupe. Commence par cet outil.",
            {"fp": {"type": "string", "description": "Un ou plusieurs FP séparés par des virgules, ex. 1/4, 1, 2"}}, requis=[])),
        (protege(fiche_monstre), schema_outil(
            "fiche_monstre", "Statistiques officielles d'un monstre (FP, XP, points de vie, classe d'armure, actions).",
            {"index": {"type": "string", "description": "Index anglais, ex. dire-wolf"}}, requis=[])),
        (protege(calculer_difficulte), schema_outil(
            "calculer_difficulte", "Calcule la difficulté d'une rencontre pour le groupe de cette campagne.",
            {"monstres": {"type": "string", "description": "index:nombre séparés par des virgules, ex. wolf:3, dire-wolf:1"}},
            requis=[])),
    ]
