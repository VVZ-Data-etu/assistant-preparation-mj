"""
L'état partagé d'une préparation : le « tableau » que tous lisent (pattern Blackboard).

Les agents ne se parlent pas entre eux : chacun rend son résultat, le code le pose ici, et
l'orchestrateur lit un résumé de ce tableau pour décider de la suite. L'état est enregistré en
JSON après chaque étape : une préparation interrompue (pause du MJ, page fermée) peut reprendre.

Le contenu de chaque champ est décrit dans docs/contrat_orchestrateur.md.
"""

import json
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path

RACINE_SORTIES = Path(__file__).resolve().parent.parent / "sorties"
STATUTS = ("en_cours", "attente_mj", "termine", "arrete")


@dataclass
class EtatPreparation:
    id: str
    campagne: str
    demande: str
    statut: str = "en_cours"
    message: str = ""
    attente: dict | None = None
    zones: list = field(default_factory=list)
    predictions: list = field(default_factory=list)
    alertes: list = field(default_factory=list)
    echanges: list = field(default_factory=list)
    choix_mj: list | None = None
    propositions: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    consommation: dict = field(default_factory=lambda: {"appels": 0, "tokens": 0})
    dernier_resultat: str = ""          # ce que l'orchestrateur lit de l'étape précédente
    avertissements: list = field(default_factory=list)
    creation: dict | None = None        # boucle créateur / gardien en cours : essais, dernière version, dernier avis
    corrections_en_file: list = field(default_factory=list)  # même erreur dans d'autres fichiers, à valider ensuite
    a_reprendre: dict | None = None     # action choisie mais pas finie : refaite sans nouvelle décision
    refus_de_suite: int = 0             # décisions impossibles à la suite, remis à 0 quand une action réussit
    tours_questions: int = 0            # discussions déjà ouvertes par l'analyste des joueurs
    monde_analyse: bool = False
    joueurs_analyses: bool = False
    cree_le: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    # --- Poser des résultats sur le tableau ---

    def ajouter_zones(self, zones):
        self._ajouter_cibles(self.zones, zones, "Z")

    def ajouter_predictions(self, predictions):
        self._ajouter_cibles(self.predictions, predictions, "J")

    @staticmethod
    def _ajouter_cibles(liste, nouvelles, prefixe):
        for cible in nouvelles:
            liste.append({**cible, "id": f"{prefixe}{len(liste) + 1}", "statut": "ouverte"})

    def ajouter_proposition(self, proposition):
        proposition["id"] = f"P{len(self.propositions) + 1}"
        self.propositions.append(proposition)
        return proposition

    # --- Retrouver un élément ---

    def cible(self, identifiant):
        """La zone (Z1) ou la prédiction (J1) qui porte cet identifiant, ou None."""
        return next((c for c in self.zones + self.predictions if c["id"] == identifiant), None)

    def proposition(self, identifiant):
        return next((p for p in self.propositions if p["id"] == identifiant), None)

    # --- Enregistrer et relire ---

    @property
    def fichier(self):
        return _dossier(self.campagne) / f"{self.id}.json"

    def enregistrer(self):
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        # écriture dans un fichier provisoire puis échange : un arrêt en plein milieu ne casse pas l'état
        provisoire = self.fichier.with_suffix(".tmp")
        provisoire.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        provisoire.replace(self.fichier)


def _dossier(campagne):
    if not re.fullmatch(r"[a-z0-9_-]+", campagne or ""):
        raise ValueError(f"Nom de campagne invalide : {campagne!r}")
    return RACINE_SORTIES / campagne / "preparations"


def charger(campagne, identifiant):
    if not re.fullmatch(r"[0-9a-f]{8}", identifiant or ""):
        raise ValueError(f"Identifiant de préparation invalide : {identifiant!r}")
    donnees = json.loads((_dossier(campagne) / f"{identifiant}.json").read_text(encoding="utf-8"))
    connus = {f.name for f in fields(EtatPreparation)}
    return EtatPreparation(**{cle: valeur for cle, valeur in donnees.items() if cle in connus})


def lister(campagne):
    """Résumé des préparations enregistrées, la plus récente d'abord."""
    etats = [charger(campagne, f.stem) for f in _dossier(campagne).glob("*.json")]
    etats.sort(key=lambda e: e.cree_le, reverse=True)
    return [{"id": e.id, "demande": e.demande, "statut": e.statut, "cree_le": e.cree_le} for e in etats]
