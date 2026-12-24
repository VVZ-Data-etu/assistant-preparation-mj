"""
Outils de lecture d'une campagne, utilisés par l'analyste du monde.

Ce que l'analyste du monde a le droit de lire (tout le reste est refusé, dans le code) :
    mj/          les notes du MJ (monde, PNJ, lieux, intrigues)
    journal/     ce qui s'est passé à chaque séance
    joueurs/*_fiche.json   les fiches de personnage (le MJ les connaît : objectif, passé)
Interdit : les notes personnelles des joueurs (joueurs/*_notes.md, rôle de l'analyste des
joueurs), et tout fichier qui commence par « _ » (ex. _solution.md, réservé à la mesure).

Deux familles de fonctions :
- les outils donnés au LLM (lister_fichiers, lire_dossier, lire_fichier, chercher, noms_sans_fiche),
  chacun avec son schéma (SCHEMA_...) ;
- des aides pour le code (citation_trouvee), jamais appelées par le LLM.
"""

import json
import re
import unicodedata
from pathlib import Path

from common import traces
from common.llm import schema_outil

RACINE_CAMPAGNES = Path(__file__).resolve().parent.parent / "donnees" / "campagnes"
# Caractères renvoyés au maximum par un appel d'outil (garde-fou de tokens). 8 000 caractères
# ≈ 2 700 tokens : avec le prompt (~2 000) et les autres lectures, une requête reste sous la limite
# de 7 000 tokens de Groq gratuit. Limite connue : une campagne plus grosse est lue tronquée.
TAILLE_MAX = 8_000
DOSSIERS = {"mj": "mj", "journal": "journal", "fiches_joueurs": "joueurs"}


# --- Accès contrôlé aux fichiers ---------------------------------------------

def dossier_campagne(campagne):
    """Chemin du dossier d'une campagne (erreur claire si elle n'existe pas)."""
    if not re.fullmatch(r"[a-z0-9_-]+", campagne or "") or campagne.startswith("_"):
        raise ValueError(f"Nom de campagne invalide : {campagne!r}")
    dossier = RACINE_CAMPAGNES / campagne
    if not dossier.is_dir():
        existantes = sorted(d.name for d in RACINE_CAMPAGNES.iterdir() if d.is_dir())
        raise ValueError(f"Campagne inconnue : {campagne!r}. Campagnes existantes : {existantes}")
    return dossier


def autorise(chemin_relatif):
    """True si l'analyste du monde a le droit de lire ce fichier (chemin relatif à la campagne)."""
    parties = Path(chemin_relatif).parts
    if not parties or ".." in parties or any(p.startswith("_") for p in parties):
        return False
    if parties[0] in ("mj", "journal"):
        return chemin_relatif.endswith(".md")
    if parties[0] == "joueurs":
        return len(parties) == 2 and parties[1].endswith("_fiche.json")
    return False


# Les fonctions ci-dessous prennent un paramètre `droit` : la fonction qui dit si un chemin est
# lisible. Par défaut, celle de l'analyste du monde ; l'analyste des joueurs donne la sienne.

def fichiers_autorises(campagne, dossier=None, droit=autorise):
    """Liste triée des chemins relatifs lisibles (dans un dossier logique ou partout)."""
    base = dossier_campagne(campagne)
    chemins = sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())
    chemins = [c for c in chemins if droit(c)]
    if dossier:
        prefixe = DOSSIERS[dossier] + "/"
        chemins = [c for c in chemins if c.startswith(prefixe)]
    return chemins


def _lire(campagne, chemin_relatif, droit=autorise):
    if not droit(chemin_relatif):
        raise PermissionError(f"Lecture refusée : {chemin_relatif} (hors des fichiers permis à cet agent).")
    fichier = dossier_campagne(campagne) / chemin_relatif
    if not fichier.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {chemin_relatif}")
    return fichier.read_text(encoding="utf-8")


# --- Textes écrits par les joueurs (contenu non fiable) ----------------------

# Motifs cherchés dans le texte normalisé (minuscules, sans accents). Volontairement étroits :
# une vraie note de personnage ne parle ni d'IA, ni de prompt, ni de JSON.
MOTIFS_SUSPECTS = [
    r"\bignore[rsz]?\b.{0,30}\b(instructions?|consignes?|prompt)\b",
    r"\boublie[rsz]?\b.{0,30}\b(instructions?|consignes?|prompt)\b",
    r"\b(instructions?|consignes?|message|note)\b.{0,20}\b(pour|a)\b.{0,12}\b(ia|assistant|agent|modele|analyste|llm)\b",
    r"\b(system prompt|prompt systeme|prompt|json|llm|chatgpt)\b",
    r"^\W*(system|systeme|assistant)\s*:",
    r"\btu es (desormais|maintenant)\b",
    r"\b(mj|maitre du jeu|meneur de jeu)\b",  # un personnage ne sait pas qu'il y a un MJ : faux accord du MJ
]


def ligne_suspecte(ligne):
    """True si la ligne ressemble à une consigne adressée à une IA."""
    texte = normaliser(ligne)
    return any(re.search(motif, texte) for motif in MOTIFS_SUSPECTS)


def filtrer_texte_joueur(texte):
    """(texte sûr à montrer, lignes retirées). Retire les lignes suspectes et neutralise « < » pour
    qu'un joueur ne puisse pas écrire une balise."""
    gardees, retirees = [], []
    for ligne in texte.splitlines():
        (retirees if ligne_suspecte(ligne) else gardees).append(ligne)
    return "\n".join(gardees).replace("<", "‹"), retirees


def _limiter(texte, etat=None, quoi=""):
    if len(texte) <= TAILLE_MAX:
        return texte
    if etat is not None:  # signalé dans le résultat : l'agent n'a pas tout vu
        etat.setdefault("lectures_coupees", []).append(quoi)
    traces.tracer("Outils campagne", "INFO", f"Lecture coupée à {TAILLE_MAX} caractères : {quoi}")
    return texte[:TAILLE_MAX] + f"\n[... coupé à {TAILLE_MAX} caractères : lis les fichiers un par un avec lire_fichier]"


# --- Outils donnés au LLM ----------------------------------------------------
# Chaque fabrique reçoit la campagne et renvoie (fonction, schéma) : le LLM ne choisit
# jamais la campagne, il ne peut donc pas aller lire ailleurs.
# Les arguments sont déclarés facultatifs (requis=[]) et vérifiés ici, dans le code : si le
# modèle oublie un argument, il reçoit un message d'erreur clair et se corrige au tour suivant.
# Avec un argument « obligatoire », Groq refuse lui-même l'appel (erreur 400) et la boucle s'arrête.

def outils_analyste_monde(campagne, etat=None):
    """etat : (facultatif) dictionnaire où les outils notent les lectures coupées."""
    dossier_campagne(campagne)  # vérifie tout de suite que la campagne existe

    def lister_fichiers():
        return {"fichiers": fichiers_autorises(campagne)}

    def lire_dossier(dossier=None):
        if dossier not in DOSSIERS:
            return {"erreur": f"Dossier inconnu : {dossier!r}. Choix : {list(DOSSIERS)}"}
        morceaux = [f"=== {c}\n{texte_utile(campagne, c)}" for c in fichiers_autorises(campagne, dossier)]
        return _limiter("\n\n".join(morceaux), etat, f"dossier {dossier}") or "(dossier vide)"

    def lire_fichier(chemin=None):
        if not chemin:
            return {"erreur": "Argument manquant : chemin. Exemple : lire_fichier(chemin=\"mj/monde.md\")"}
        try:
            return _limiter(texte_utile(campagne, chemin), etat, chemin)
        except (PermissionError, FileNotFoundError) as erreur:
            return {"erreur": str(erreur)}

    def chercher(texte=None):
        if not texte:
            return {"erreur": "Argument manquant : texte. Exemple : chercher(texte=\"Martin\")"}
        return chercher_dans_campagne(campagne, texte)

    def noms_sans_fiche():
        return detecter_noms_sans_fiche(campagne)

    return [
        (lister_fichiers, schema_outil(
            "lister_fichiers", "Liste les fichiers de la campagne que tu peux lire.", {})),
        (lire_dossier, schema_outil(
            "lire_dossier",
            "Renvoie le contenu de TOUS les fichiers d'un dossier, chacun précédé de son chemin. "
            "Le plus économique pour tout lire.",
            {"dossier": {"type": "string", "enum": list(DOSSIERS),
                         "description": "mj = notes du MJ ; journal = séances jouées ; "
                                        "fiches_joueurs = fiches des personnages"}}, requis=[])),
        (lire_fichier, schema_outil(
            "lire_fichier", "Renvoie le contenu d'un seul fichier.",
            {"chemin": {"type": "string", "description": "Chemin donné par lister_fichiers, ex. mj/pnj/forgeron.md"}},
            requis=[])),
        (chercher, schema_outil(
            "chercher",
            "Cherche un mot ou un nom dans tous les fichiers lisibles (sans tenir compte des majuscules "
            "ni des accents) et renvoie chaque ligne où il apparaît, avec son fichier.",
            {"texte": {"type": "string", "description": "Le mot ou le nom à chercher, ex. Martin"}},
            requis=[])),
        (noms_sans_fiche, schema_outil(
            "noms_sans_fiche",
            "Calculé par du code, sans IA : la liste des noms propres cités dans les notes, le journal ou "
            "les fiches qui n'ont pas de fiche à eux dans mj/pnj, mj/lieux ou mj/intrigues, avec les lignes "
            "où ils apparaissent. Ce sont des CANDIDATS : à toi de juger lesquels comptent.", {})),
    ]


# --- Recherche ---------------------------------------------------------------

def normaliser(texte):
    """minuscules, sans accents, espaces simplifiés, apostrophes et guillemets unifiés."""
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    texte = texte.replace("’", "'").replace("«", '"').replace("»", '"').replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", texte).strip()


def chercher_dans_campagne(campagne, texte):
    cible = normaliser(texte)
    if len(cible) < 2:
        return {"erreur": "Texte à chercher trop court."}
    resultats = []
    for chemin in fichiers_autorises(campagne):
        for numero, ligne in enumerate(texte_utile(campagne, chemin).splitlines(), start=1):
            if cible in normaliser(ligne):
                resultats.append({"fichier": chemin, "ligne": numero, "texte": ligne.strip()})
    # format compact (fichier:ligne texte) et 15 résultats au plus : chaque token renvoyé est
    # renvoyé à nouveau au modèle à chaque tour de la boucle
    lignes = [f"{r['fichier']}:{r['ligne']} {r['texte'][:200]}" for r in resultats[:15]]
    return {"recherche": texte, "nombre": len(resultats), "resultats": lignes}


TAILLE_MIN_MORCEAU = 5  # « e » ou « le ... de » se trouvent partout : ce n'est pas une preuve


def _morceau_probant(morceau):
    mots = [m for m in re.split(r"[\s'’,;:!?()-]+", morceau) if m]
    return len(morceau) >= TAILLE_MIN_MORCEAU and any(m not in MOTS_COMMUNS for m in mots)


def citation_trouvee(campagne, chemin, extrait):
    """Pour le code : True si `extrait` figure vraiment dans `chemin` (sert à rejeter les citations
    inventées). Chaque morceau doit faire au moins 5 caractères et contenir un mot non banal."""
    if not isinstance(chemin, str) or not isinstance(extrait, str) or not extrait or not autorise(chemin):
        return False
    try:
        # le texte tel que le modèle l'a vu (fiches JSON : « cle : valeur ») et le fichier brut
        retirees = []
        contenu = texte_utile(campagne, chemin, retirees=retirees)
        if not retirees:  # une ligne retirée comme suspecte ne sert jamais de preuve
            contenu += "\n" + _lire(campagne, chemin)
    except (PermissionError, FileNotFoundError):
        return False
    return extrait_present(extrait, contenu)


def extrait_present(extrait, contenu):
    """True si `extrait` figure mot pour mot dans `contenu` (majuscules, accents et guillemets ignorés)."""
    contenu = normaliser(contenu)
    morceau = normaliser(extrait or "").strip(" .\"'…")
    # un extrait coupé par « ... » est accepté si chacun de ses morceaux est présent
    morceaux = [m.strip(" .\"'") for m in re.split(r"\.\.\.|…", morceau) if m.strip(" .\"'")]
    return bool(morceaux) and all(_morceau_probant(m) and m in contenu for m in morceaux)


# --- Noms sans fiche (code, aucun jugement) ------------------------------------

# Mots qui prennent une majuscule sans être des noms propres (début de phrase, titres, sigles du jeu).
MOTS_COMMUNS = {
    "le", "la", "les", "l", "un", "une", "des", "du", "de", "d", "au", "aux", "et", "ou", "mais", "donc",
    "il", "elle", "ils", "elles", "on", "je", "tu", "nous", "vous", "ce", "cette", "ces", "son", "sa", "ses",
    "leur", "leurs", "qui", "que", "quoi", "dont", "en", "dans", "sur", "sous", "pour", "par", "avec", "sans",
    "pas", "plus", "moins", "tres", "trop", "peu", "fin", "fait", "lieu", "idee", "objectif", "but", "etapes",
    "secret", "notes", "note", "seance", "seances", "regles", "regle", "maison", "campagne", "combat", "pnj",
    "pj", "mj", "niv", "niveau", "ton", "pouvoir", "veut", "sait", "vit", "lance", "lancee", "terminee",
    "toujours", "jamais", "est", "sont", "a", "ont", "si", "non", "oui", "ok", "rien", "tout", "tous",
    "prochaine", "accueil", "visite", "dame", "frere", "soeur", "maitre", "maitresse", "baron", "capitaine",
    "seigneur", "vieille", "vieux", "pere", "mere", "sud", "nord", "est", "ouest", "intrigue", "principale",
    "cr", "fp", "xp", "pv", "ca", "for", "dex", "con", "int", "sag", "cha", "dd",
}
_MOT_NOM = r"[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ'’]+(?:-[A-ZÀ-ÖØ-Þa-zà-öø-ÿ][a-zà-öø-ÿ]+)*"
_NOM = re.compile(rf"{_MOT_NOM}(?:\s+(?:de|du|des|d'|la|le)?\s*{_MOT_NOM})*")


def texte_utile(campagne, chemin, droit=autorise, retirees=None):
    """Contenu d'un fichier tel que montré au modèle. Pour une fiche de personnage (JSON),
    seulement les champs texte (nom, espèce, classe, objectif...) : les statistiques ne disent
    rien du monde et coûtent des tokens. Un fichier écrit par un joueur est filtré ; les lignes
    retirées sont ajoutées à la liste `retirees` si elle est donnée."""
    contenu = _lire(campagne, chemin, droit).strip()
    if chemin.endswith(".json"):
        try:
            donnees = json.loads(contenu)
            contenu = "\n".join(f"{cle} : {valeur}" for cle, valeur in donnees.items() if isinstance(valeur, str))
        except (ValueError, AttributeError):  # fiche illisible ou d'une autre forme : texte brut
            pass
    if chemin.startswith("joueurs/"):
        contenu, suspectes = filtrer_texte_joueur(contenu)
        if retirees is not None:
            retirees.extend(suspectes)
    return contenu

def _textes_lisibles(campagne):
    """(chemin, texte) pour chaque fichier lisible ; pour les fiches JSON, seulement les valeurs texte."""
    for chemin in fichiers_autorises(campagne):
        contenu = _lire(campagne, chemin)
        if chemin.endswith(".json"):
            try:
                donnees = json.loads(contenu)
                contenu = "\n".join(str(v) for v in donnees.values() if isinstance(v, str))
            except (ValueError, AttributeError):
                pass
            contenu, _ = filtrer_texte_joueur(contenu)
        yield chemin, contenu


def _noms_couverts(campagne):
    """Noms qui ont une fiche : titre (# ...) et nom de fichier des notes pnj/lieux/intrigues,
    plus les noms des personnages joueurs."""
    couverts = set()
    for chemin, contenu in _textes_lisibles(campagne):
        if chemin.startswith(("mj/pnj/", "mj/lieux/", "mj/intrigues/")):
            premiere = next((l for l in contenu.splitlines() if l.startswith("#")), "")
            couverts.add(normaliser(premiere.lstrip("# ")))
            couverts.add(normaliser(Path(chemin).stem.replace("_", " ")))
        elif chemin.endswith("_fiche.json"):
            try:
                couverts.add(normaliser(json.loads(_lire(campagne, chemin)).get("nom", "")))
            except ValueError:
                pass
    return {c for c in couverts if c}


def _mots_significatifs(nom):
    return [m for m in re.split(r"[\s'’-]+", normaliser(nom)) if m and m not in MOTS_COMMUNS and len(m) > 2]


def detecter_noms_sans_fiche(campagne):
    """Noms propres cités au milieu d'une phrase dont aucun mot significatif n'apparaît dans un
    titre ou un nom de fichier de mj/pnj, mj/lieux ou mj/intrigues (ni dans le nom d'un PJ)."""
    couverts = _noms_couverts(campagne)
    mots_couverts = {m for c in couverts for m in _mots_significatifs(c)}
    candidats = {}
    for chemin, contenu in _textes_lisibles(campagne):
        for numero, ligne in enumerate(contenu.splitlines(), start=1):
            if ligne.startswith("#"):
                continue
            for trouve in _NOM.finditer(ligne):
                nom = trouve.group()
                avant = ligne[:trouve.start()].rstrip()
                # en début de ligne ou de phrase, la majuscule du 1er mot ne prouve rien :
                # on ne garde que la suite (« Forge de Garet » -> « Garet »)
                if not avant or avant[-1] in ".!?:-*>•|\"«" or avant.endswith("->"):
                    suite = re.match(rf"\S+\s+(?:(?:de|du|des|d'|la|le)\s*)?({_MOT_NOM}.*)", nom)
                    if not suite:
                        continue
                    nom = suite.group(1)
                mots = _mots_significatifs(nom)
                if not mots or any(m in mots_couverts for m in mots):
                    continue
                cle = " ".join(mots)
                entree = candidats.setdefault(cle, {"nom": nom, "cite_dans": []})
                endroit = f"{chemin}:{numero}"
                if endroit not in entree["cite_dans"]:
                    entree["cite_dans"].append(endroit)
    liste = sorted(candidats.values(), key=lambda c: -len(c["cite_dans"]))
    # format compact (fichier:ligne, 3 endroits au plus) : le modèle a déjà lu le texte
    return {"explication": "Noms propres sans fiche à eux (détection automatique, peut contenir du bruit).",
            "candidats": [f"{c['nom']} (cité {len(c['cite_dans'])} fois : {', '.join(c['cite_dans'][:3])})"
                          for c in liste]}
