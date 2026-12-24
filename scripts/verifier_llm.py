"""
Vérifie que la connexion au modèle fonctionne (phase 0 du plan).

Inspiré de demo_bloc1/1_appel_simple.py du kit du cours : un seul appel, sans outil,
puis le tableau des tokens consommés. Si ce script marche, le .env est bon.

Lancer (depuis la racine du dépôt, .venv activé) :  python scripts/verifier_llm.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # pour importer common/
from common import traces
from common.llm import MODELE, chat
from outils import reglages_llm

traces.titre(f"Vérification de la connexion au modèle ({MODELE})")

messages = [
    {"role": "system", "content": "Tu aides un maître du jeu (MJ) à préparer sa séance de jeu de rôle."},
    {"role": "user", "content": "En une phrase : qu'est-ce qu'un PNJ ?"},
]
reponse = chat(messages, agent="Test connexion")
traces.encadre(reponse.content, "Réponse du modèle", "magenta")
reglages_llm.resume_couts()
