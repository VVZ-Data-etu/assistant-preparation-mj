"""
Le panneau de traces : quel agent travaille, sur quoi, et combien de tokens il consomme.

common/traces.py appelle Panneau.recevoir() à CHAQUE événement (definir_ecouteur). C'est ce qui rend
le panneau « en direct » : on redessine les zones pendant que les agents tournent.
"""

import json
import re
import threading

import streamlit as st

from common import llm

# $ par million de tokens (entrée, sortie), les mêmes que common/llm.py. Modèle absent : aucun coût affiché.
PRIX = {"qwen/qwen3.8-27b": (0.80, 4.00)}
COULEURS = ["blue", "green", "orange", "violet", "red", "gray"]

# Nom d'outil -> phrase pour le MJ. Un outil absent de la liste n'est montré que dans le panneau.
PHRASES = {
    "lire_dossier": "lit les notes de la campagne",
    "lire_fichier": "lit un fichier de la campagne",
    "chercher": "cherche un détail dans les notes",
    "noms_sans_fiche": "repère les noms qui n'ont pas de fiche",
}


def nombre(n):
    return f"{n:,}".replace(",", " ")


def cout(entree, sortie):
    """Coût estimé en texte, ou None si on ne connaît pas le prix du modèle."""
    if llm.MODELE not in PRIX:
        return None
    prix_entree, prix_sortie = PRIX[llm.MODELE]
    return f"{(entree * prix_entree + sortie * prix_sortie) / 1_000_000:.4f} $"


def totaux_par_agent(evenements):
    """{agent: {"appels", "entree", "sortie"}}, dans l'ordre d'apparition des agents."""
    totaux = {}
    for evt in evenements:
        if evt["type"] == "LLM":
            t = totaux.setdefault(evt["agent"], {"appels": 0, "entree": 0, "sortie": 0})
            t["appels"] += 1
            t["entree"] += evt.get("prompt_tokens", 0)
            t["sortie"] += evt.get("completion_tokens", 0)
    return totaux


def relire(fichier):
    """Toutes les traces d'une préparation enregistrée : décisions, tokens et attentes restent visibles."""
    if not fichier.exists():
        return []
    return [json.loads(ligne) for ligne in fichier.read_text(encoding="utf-8").splitlines()]


def ajouter_traces(fichier, evenements):
    fichier.parent.mkdir(parents=True, exist_ok=True)
    with open(fichier, "a", encoding="utf-8") as sortie:
        for evt in evenements:
            sortie.write(json.dumps(evt, ensure_ascii=False, default=str) + "\n")


def phrase(evt):
    """Traduit une trace en phrase pour le MJ, ou None si elle ne l'intéresse pas."""
    if evt["type"] == "DÉCISION":
        return f"**{evt['agent']}** choisit la suite : {court(evt.get('raison') or evt['texte'])}"
    if evt["type"] == "INFO" and "429" in evt["texte"]:  # l'offre gratuite de Groq limite les tokens par minute
        duree = re.search(r"dans (\d+) s", evt["texte"])
        return f"**{evt['agent']}** attend {duree[1] + ' s' if duree else 'un peu'} : limite de Groq par minute (429)"
    if evt["type"] == "INFO" and evt["texte"].startswith(("Essai ", "Analyse réutilisée")):
        return f"**{evt['agent']}** : {court(evt['texte'])}"
    if evt["type"] == "ACTION" and evt.get("outil") in PHRASES:
        return f"**{evt['agent']}** {PHRASES[evt['outil']]}"
    if evt["type"] == "RÉPONSE" and evt["agent"] != "Orchestrateur":
        return f"**{evt['agent']}** a terminé"
    return None


def activite(evenements):
    """Quel agent travaille et sur quoi : le dernier agent vu, et sa dernière trace hors comptage de tokens."""
    agent = evenements[-1]["agent"]
    for evt in reversed(evenements):
        if evt["agent"] == agent and evt["type"] not in ("LLM", "OBSERVATION"):
            return phrase(evt) or f"**{agent}** : {court(evt['texte'], 140)}"
    return f"**{agent}** travaille"


class Panneau:
    def __init__(self, evenements, fichier=None):
        """evenements : la liste gardée dans st.session_state, complétée à chaque trace reçue.
        fichier : (facultatif) où enregistrer les traces, pour les retrouver en rouvrant la préparation."""
        self.evenements = evenements
        self.fichier = fichier
        self.execution = threading.get_ident()  # Streamlit exécute chaque page dans son propre fil
        self.boite_etapes = None  # st.status du fil de discussion, présent seulement pendant le travail
        st.subheader("Agents en direct")
        self.zone_actif = st.empty()
        self.zone_compteurs = st.empty()
        self.zone_agents = st.empty()
        st.caption("Traces, la plus récente en haut")
        self.zone_traces = st.empty()
        self.dessiner()

    def recevoir(self, evt):
        if threading.get_ident() != self.execution:
            st.stop()  # trace d'une ancienne page (rechargée ou fermée) : ses agents s'arrêtent ici
        self.evenements.append(evt)
        if self.fichier:
            ajouter_traces(self.fichier, [evt])
        self.dessiner(en_cours=True)
        texte = phrase(evt)
        if texte and self.boite_etapes:
            self.boite_etapes.markdown(texte)

    def enregistrer_dans(self, fichier):
        """Une préparation vient de commencer : range ses premières traces, puis les suivantes."""
        self.fichier = fichier
        ajouter_traces(fichier, self.evenements)

    def couleur(self, agent):
        agents = list(dict.fromkeys(e["agent"] for e in self.evenements))
        return COULEURS[agents.index(agent) % len(COULEURS)]

    def dessiner(self, en_cours=False):
        if en_cours and self.evenements:
            self.zone_actif.info(activite(self.evenements))
        else:
            self.zone_actif.info("Aucun agent ne travaille.")

        totaux = totaux_par_agent(self.evenements)
        entree = sum(t["entree"] for t in totaux.values())
        sortie = sum(t["sortie"] for t in totaux.values())
        with self.zone_compteurs.container():
            colonnes = st.columns(3)
            colonnes[0].metric("Tokens entrée", nombre(entree))
            colonnes[1].metric("Tokens sortie", nombre(sortie))
            colonnes[2].metric("Cumul", nombre(entree + sortie), cout(entree, sortie),
                               delta_color="off", delta_arrow="off")
        if totaux:
            lignes = ["| Agent | Appels | Entrée | Sortie | Cumul |", "|---|---:|---:|---:|---:|"]
            for agent, t in totaux.items():
                lignes.append(f"| :{self.couleur(agent)}[**{agent}**] | {t['appels']} | {nombre(t['entree'])} "
                              f"| {nombre(t['sortie'])} | {nombre(t['entree'] + t['sortie'])} |")
            self.zone_agents.markdown("\n".join(lignes))

        with self.zone_traces.container(height=420):
            for texte in reversed(self.lignes_traces()):
                st.markdown(texte)

    def lignes_traces(self):
        lignes, cumul = [], 0
        for evt in self.evenements:
            debut = f"`{evt['heure']}` :{self.couleur(evt['agent'])}[**{evt['agent']}**]"
            if evt["type"] == "LLM":
                e, s = evt.get("prompt_tokens", 0), evt.get("completion_tokens", 0)
                cumul += e + s
                lignes.append(f"{debut} · appel LLM : {nombre(e)} entrée, {nombre(s)} sortie, cumul {nombre(cumul)}")
            else:
                lignes.append(f"{debut} · *{evt['type'].lower()}* : {court(evt['texte'])}")
        return lignes


def propre(texte):
    """Neutralise le Markdown d'un texte écrit par un LLM : ni lien, ni image, ni mise en page parasite."""
    return "".join("\\" + c if c in "\\`*_[]<>$:#|~!" else c for c in str(texte))


def court(texte, longueur=200):
    """Une seule ligne, coupée, sans Markdown."""
    texte = " ".join(str(texte).split())
    return propre(texte[:longueur] + " [...]" if len(texte) > longueur else texte)
