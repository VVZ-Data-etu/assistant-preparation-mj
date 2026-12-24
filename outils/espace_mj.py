"""
L'espace de travail du MJ : la copie des notes que les agents lisent et où le code écrit.

Les campagnes de donnees/campagnes/ sont le jeu de test : elles ne changent jamais. À la première
préparation, la campagne est copiée dans espace_mj/<campagne>/ (hors Git), sans les fichiers « _ »
(solution et mesure). C'est là que vont les ajouts validés, l'historique et les préférences.

ecrire() est la SEULE fonction du projet qui modifie des notes. Aucun agent ne la reçoit comme
outil : elle n'est appelée que par orchestrateur/preparation.py, quand le MJ a validé.
"""

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

from outils import campagne as lecture

RACINE = Path(__file__).resolve().parent.parent
MODELES = RACINE / "donnees" / "campagnes"
ESPACE = RACINE / "espace_mj"
MAX_PREFERENCES = 8  # refus relus par les agents : les plus récents (chaque ligne coûte des tokens)


class EcritureRefusee(Exception):
    """L'écriture demandée sort du cadre prévu : rien n'a été modifié."""


# --- Ouvrir, lister, remettre à zéro ---

def campagnes():
    return sorted(d.name for d in MODELES.iterdir() if d.is_dir() and not d.name.startswith("_"))


def _copie(campagne):
    if campagne not in campagnes():
        raise ValueError(f"Campagne inconnue : {campagne!r}. Campagnes existantes : {campagnes()}")
    return ESPACE / campagne


def ouvrir(campagne):
    """Crée la copie de travail si besoin, et fait lire cette copie à tous les outils des agents."""
    copie = _copie(campagne)
    if not copie.exists():
        shutil.copytree(MODELES / campagne, copie, ignore=shutil.ignore_patterns("_*"))
    lecture.RACINE_CAMPAGNES = ESPACE
    return copie


def reinitialiser(campagne):
    """Remet les notes dans leur état de départ (efface les ajouts, l'historique et les préférences)."""
    copie = _copie(campagne)
    if copie.exists():
        shutil.rmtree(copie)
    return ouvrir(campagne)


def fichiers(campagne):
    """Les notes du MJ (dossier mj/), pour les montrer dans l'interface."""
    ouvrir(campagne)
    return [c for c in lecture.fichiers_autorises(campagne) if c.startswith("mj/")]


def lire(campagne, fichier):
    """Le texte d'une de ces notes."""
    if fichier not in fichiers(campagne):
        raise FileNotFoundError(f"Note introuvable : {fichier}")
    return (_copie(campagne) / fichier).read_text(encoding="utf-8")


def empreinte(campagne):
    """Change dès qu'une note lisible par l'analyste du monde change : sert à réutiliser une analyse."""
    base = lecture.dossier_campagne(campagne)
    somme = hashlib.sha256()
    for chemin in lecture.fichiers_autorises(campagne):
        somme.update(chemin.encode() + b"\0" + (base / chemin).read_bytes() + b"\0")
    return somme.hexdigest()[:12]


# --- Écrire (après validation du MJ) ---

def _ajouter_ligne(fichier, entree):
    with open(fichier, "a", encoding="utf-8") as f:
        f.write(json.dumps(entree, ensure_ascii=False) + "\n")


def ecrire(campagne, chemin, mode, contenu, ancien=None, origine=""):
    """
    mode : creer (nouveau fichier), ajouter (à la fin), remplacer (`ancien`, présent une seule fois).
    La version précédente du fichier est gardée dans _historique/. Renvoie le chemin écrit.
    """
    base = lecture.dossier_campagne(campagne)
    if not chemin.startswith("mj/") or not lecture.autorise(chemin):
        raise EcritureRefusee(f"Écriture refusée hors des notes du MJ : {chemin}")
    fichier = base / chemin
    existe = fichier.is_file()
    avant = fichier.read_text(encoding="utf-8") if existe else ""

    if mode == "creer":
        if existe:
            raise EcritureRefusee(f"{chemin} existe déjà.")
        apres = contenu.strip() + "\n"
    elif mode == "ajouter":
        apres = (avant.rstrip() + "\n\n" if avant else "") + contenu.strip() + "\n"
    elif mode == "remplacer":
        if not ancien or avant.count(ancien) != 1:
            raise EcritureRefusee(f"Le passage à remplacer n'est pas (ou plus) unique dans {chemin}.")
        apres = avant.replace(ancien, contenu.strip())
    else:
        raise EcritureRefusee(f"Mode d'écriture inconnu : {mode!r}")

    historique = base / "_historique"
    historique.mkdir(exist_ok=True)
    maintenant = datetime.now()
    sauvegarde = None
    if existe:
        sauvegarde = f"{maintenant:%Y%m%d_%H%M%S_%f}_{fichier.name}"
        (historique / sauvegarde).write_text(avant, encoding="utf-8")
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(apres, encoding="utf-8")
    _ajouter_ligne(historique / "historique.jsonl", {
        "date": maintenant.isoformat(timespec="seconds"), "fichier": chemin, "mode": mode,
        "origine": origine, "version_precedente": sauvegarde})
    return chemin


# --- Mémoire des préférences du MJ ---

def retenir_refus(campagne, nature, titre, raison):
    """Garde la raison d'un refus : le créateur et le gardien la relisent, aussi aux préparations suivantes."""
    _ajouter_ligne(lecture.dossier_campagne(campagne) / "_preferences.jsonl", {
        "date": datetime.now().isoformat(timespec="seconds"), "nature": nature, "titre": titre, "raison": raison})


def preferences(campagne):
    """Les derniers refus du MJ, en une ligne chacun."""
    fichier = lecture.dossier_campagne(campagne) / "_preferences.jsonl"
    if not fichier.is_file():
        return []
    refus = [json.loads(ligne) for ligne in fichier.read_text(encoding="utf-8").splitlines() if ligne.strip()]
    return [f"{r['nature']} « {r['titre']} » refusé : {r['raison']}" for r in refus[-MAX_PREFERENCES:]]
