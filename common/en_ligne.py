"""
Mettre une application Streamlit en ligne (séance 4, voir production/).

Sur votre ordinateur, la clé est dans le fichier .env. En ligne (Streamlit Community Cloud), il n'y a
pas de .env : le .env ne va JAMAIS sur GitHub. La clé est collée dans les « Secrets » de l'application
(format TOML), et Streamlit les donne au programme par st.secrets.

    charger_secrets()        -> copie les secrets dans les variables d'environnement.
                                À appeler AVANT « from common import llm » : llm.py lit sa clé à l'import.
    demander_mot_de_passe()  -> si le secret MOT_DE_PASSE existe, la page demande ce mot de passe.
    bouton_traces()          -> un bouton pour télécharger traces.jsonl (les coûts de la version en ligne).
"""

import hmac
import os
from pathlib import Path

import streamlit as st

FICHIER_TRACES = Path(__file__).resolve().parent.parent / "traces.jsonl"  # le même que common/llm.py


def charger_secrets():
    """
    Copie les secrets de premier niveau (LLM_API_KEY = "...", MOT_DE_PASSE = "..." ) dans os.environ.
    Sans fichier de secrets (sur votre ordinateur), ne fait rien : le .env sert, comme d'habitude.
    Renvoie la liste des noms copiés (jamais les valeurs).
    """
    if not st.secrets.load_if_toml_exists():  # pas de .streamlit/secrets.toml : normal en local
        return []
    copies = []
    for nom, valeur in st.secrets.items():
        if isinstance(valeur, (str, int, float, bool)):  # les sections [xxx] ne deviennent pas des variables
            os.environ[nom] = str(valeur)
            copies.append(nom)
    return copies


def demander_mot_de_passe():
    """
    Si MOT_DE_PASSE est défini (secret ou .env), la page s'arrête tant que le bon mot de passe
    n'a pas été tapé. hmac.compare_digest compare sans laisser deviner le mot de passe par le temps de réponse.
    Renvoie True si la page est protégée.
    """
    attendu = os.getenv("MOT_DE_PASSE", "")
    if not attendu:
        return False
    if st.session_state.get("mot_de_passe_ok"):
        return True
    saisie = st.text_input("Mot de passe", type="password")
    if saisie and hmac.compare_digest(saisie, attendu):
        st.session_state.mot_de_passe_ok = True
        st.rerun()
    if saisie:
        st.error("Mot de passe incorrect.")
    st.stop()


def bouton_traces():
    """Un bouton pour récupérer traces.jsonl : en ligne, c'est le seul moyen de mesurer les coûts réels."""
    if FICHIER_TRACES.exists():
        st.download_button("Télécharger traces.jsonl", FICHIER_TRACES.read_bytes(),
                           file_name="traces.jsonl", mime="application/json")
    else:
        st.caption("Pas encore de traces : posez une question d'abord.")
