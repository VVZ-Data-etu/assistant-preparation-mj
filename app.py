"""
Interface Streamlit de l'assistant de préparation de séance.

Lancer (depuis la racine du dépôt, .venv activé) :  streamlit run app.py

À gauche, la conversation : le MJ écrit sa demande, répond aux questions, choisit les zones à
traiter, puis valide, modifie ou refuse chaque proposition.
À droite, le panneau de traces : l'agent qui travaille, sur quoi, et ses tokens.

Streamlit relance tout ce script à chaque clic. L'état de la préparation vit donc dans
st.session_state, et le système ne bloque jamais en attendant le MJ (docs/contrat_orchestrateur.md) :
    clic -> on range l'étape à faire dans `travail` -> la page se redessine avec « Arrêter »
         -> repondre() puis avancer() font travailler les agents jusqu'à la prochaine pause.
Inspiré de code/template_projet/app.py (kit du cours).
"""

import dataclasses
import shutil
import traceback
import uuid

import streamlit as st

from common import llm, traces
from interface import simulation
from interface.panneau import Panneau, propre, relire
from orchestrateur import preparation
from outils import espace_mj, reglages_llm

st.set_page_config(page_title="Préparation de séance", layout="wide")
reglages_llm.appliquer()  # attentes plus longues après une erreur 429 de Groq

memoire = st.session_state
memoire.setdefault("fil", [])              # la conversation affichée : {"role", "texte"}
memoire.setdefault("traces", [])           # les événements reçus des agents
memoire.setdefault("etat", None)           # l'EtatPreparation en cours (l'état partagé des agents)
memoire.setdefault("travail", None)        # l'étape à exécuter : une fonction sans argument, ou None

VERIFICATIONS = {"code": "contrôle en code", "legere": "vérification légère", "complete": "vérification complète"}
VERDICTS = {"accepte": "accepté", "a_corriger": "à corriger"}


# --- Ce que font les boutons ------------------------------------------------------------

def dire(role, texte):
    message = {"role": role, "texte": texte}
    if memoire.fil[-1:] != [message]:  # le même arrêt deux fois de suite ne s'empile pas
        memoire.fil.append(message)


def continuer():
    memoire.travail = lambda: systeme.avancer(memoire.etat)


def repondre(reponse, texte):
    dire("user", texte)

    def travail():
        try:
            memoire.etat = systeme.repondre(memoire.etat, reponse)
        except preparation.ReponseInvalide as erreur:  # rien n'a changé : la même question reste affichée
            dire("assistant", propre(erreur))
            return memoire.etat
        return systeme.avancer(memoire.etat)
    memoire.travail = travail


def arreter():
    """Le clic interrompt le script à la trace suivante : aucun nouvel appel au modèle ne part.
    On repart du dernier état enregistré, qui est toujours complet."""
    memoire.travail = None
    memoire.etat = systeme.charger(memoire.etat.campagne, memoire.etat.id)
    dire("assistant", "Arrêté à votre demande. Ce que vous aviez déjà validé reste dans vos notes.")


def recommencer():
    memoire.fil, memoire.traces, memoire.etat, memoire.travail = [], [], None, None


def fichier_traces(etat):
    """Les traces sont rangées à côté de l'état de la préparation."""
    return etat.fichier.with_suffix(".traces.jsonl")


def reprendre(identifiant, en_copie=False):
    """Rouvre une préparation enregistrée, par exemple après avoir fermé la page.
    en_copie : travaille sur un double, l'original reste intact (pour répéter une démo)."""
    recommencer()
    etat = systeme.charger(campagne, identifiant)
    if en_copie:
        original = fichier_traces(etat)
        etat = dataclasses.replace(etat, id=uuid.uuid4().hex[:8])
        etat.enregistrer()
        if original.exists():
            shutil.copyfile(original, fichier_traces(etat))
    memoire.etat = etat
    memoire.traces = relire(fichier_traces(etat))
    dire("user", propre(etat.demande))
    dire("assistant", "Préparation rouverte là où elle s'était arrêtée.")
    if not memoire.traces and etat.consommation["tokens"]:  # faite dans le terminal, sans l'interface
        dire("assistant", f"Elle a déjà utilisé {etat.consommation['tokens']} tokens en {etat.consommation['appels']} "
                          "appels, hors de cette interface : ils ne sont pas dans le panneau.")
    annoncer_la_fin()


def annoncer_la_fin():
    if memoire.etat.statut == "termine":
        dire("assistant", bilan_en_texte(systeme.bilan(memoire.etat)))
    elif memoire.etat.statut == "arrete":
        raison = memoire.etat.message.split("\n")[0].rstrip(" :.")  # la suite est technique : elle reste dans les traces
        dire("assistant", f"La préparation s'est arrêtée : {propre(raison)}. "
                          "Rien n'est perdu, vous pouvez la continuer.")


def bilan_en_texte(bilan):
    lignes = [propre(bilan["resume"])]
    if bilan["ecrits"]:
        titre = "Validé (simulation, rien n'est écrit)" if simule else "Ajouté à vos notes"
        lignes.append(f"**{titre} :** " + ", ".join(f"{propre(e['titre'])} (`{e['fichier']}`)" for e in bilan["ecrits"]))
    if bilan["refusees"]:
        lignes.append("**Refusé :** " + ", ".join(f"{propre(r['titre'])} ({propre(r['raison'])})"
                                                  for r in bilan["refusees"]))
    if bilan["non_traitees"]:
        lignes.append("**Repéré mais non traité :** " + ", ".join(propre(t) for t in bilan["non_traitees"]))
    return "\n\n".join(lignes)


# --- Barre latérale : la campagne -------------------------------------------------------

occupe = memoire.travail is not None
ouverte = memoire.etat is not None  # on ne change pas de campagne au milieu d'une préparation
with st.sidebar:
    st.header("Campagne")
    campagne = st.selectbox("Campagne à préparer", espace_mj.campagnes(), disabled=ouverte)
    simule = st.toggle("Agents simulés (sans LLM)", disabled=ouverte)
    systeme = simulation if simule else preparation
    st.button("Nouvelle préparation", on_click=recommencer, disabled=occupe or not ouverte, width="stretch")

    enregistrees = {p["id"]: p for p in systeme.lister(campagne)}
    if enregistrees and not ouverte:
        choisie = st.selectbox("Préparations enregistrées", enregistrees,
                               format_func=lambda i: f"{enregistrees[i]['cree_le'][5:16]} {enregistrees[i]['demande']}")
        st.button("Rouvrir", on_click=reprendre, args=(choisie,), width="stretch")
        if not simule:
            st.button("Rouvrir une copie", on_click=reprendre, args=(choisie, True), width="stretch",
                      help="L'original reste intact : utile pour répéter une démo.")

    with st.expander("Lire les notes de la campagne"):
        notes = espace_mj.fichiers(campagne)
        fichier = st.selectbox("Fichier", notes, disabled=occupe)
        if fichier:
            st.text(espace_mj.lire(campagne, fichier))
    with st.expander("Remettre les notes de départ"):
        st.caption("Efface les ajouts validés dans cette campagne.")
        st.button("Remettre à zéro", on_click=espace_mj.reinitialiser, args=(campagne,), disabled=ouverte)
    if not simule:
        st.caption(f"Modèle : {llm.MODELE}")


# --- Les trois pauses où le MJ décide ---------------------------------------------------

def afficher_questions(attente):
    with st.form("questions"):
        st.markdown(f"**{attente['agent']}** a besoin de vous")
        reponses = []
        for numero, question in enumerate(attente["questions"]):
            choix = None
            if question["options"]:
                choix = st.radio(propre(question["texte"]), question["options"], index=None, key=f"choix_{numero}",
                                 format_func=propre)
            libelle = "Votre explication, ou votre propre réponse" if question["options"] else propre(question["texte"])
            libre = st.text_input(libelle, key=f"libre_{numero}")
            # l'option d'abord : l'orchestrateur la reconnaît au début de la réponse
            reponses.append(" : ".join(partie for partie in (choix, libre.strip()) if partie))
        if st.form_submit_button("Répondre", type="primary"):
            repondre({"reponses": reponses}, "\n\n".join(
                f"{propre(q['texte'])} **{propre(r or 'sans réponse')}**"
                for q, r in zip(attente["questions"], reponses)))
            st.rerun()


def afficher_choix(attente):
    with st.form("choix"):
        st.markdown(f"**{propre(attente['question'])}**")
        coches = {}
        for option in attente["options"]:
            coches[option["id"]] = st.checkbox(f"{propre(option['titre'])} (priorité {option['priorite']})",
                                               key=f"zone_{option['id']}")
            st.caption(propre(option["resume"]))
        if st.form_submit_button("Continuer avec ma sélection", type="primary"):
            retenus = [o for o in attente["options"] if coches[o["id"]]]
            repondre({"choix": [o["id"] for o in retenus]},
                     "Je veux préparer : " + (", ".join(propre(o["titre"]) for o in retenus) or "rien de tout cela"))
            st.rerun()


def afficher_avis_du_gardien(p):
    if p["nature"] == "correction":
        st.info("Correction rédigée d'après votre réponse. Aucun autre agent ne l'a relue : vérifiez-la.")
        return
    if p["problemes_restants"]:
        st.error("Le gardien n'est toujours pas d'accord après le dernier essai. À vous de trancher.")
        afficher_problemes(p["problemes_restants"])
    elif not p["avertissements"]:  # un avertissement veut dire que la vérification n'est pas complète
        st.success("Le gardien accepte cette version.")
    if p["essais"]:
        afficher_essais(p["essais"])


def afficher_source(source):
    origine = "votre réponse" if source["fichier"] == "reponse_mj" else source["fichier"]
    st.caption(f"{origine} : « {propre(source['extrait'])} »")


def afficher_essais(essais):
    """Le dialogue entre le créateur et le gardien : ce que le gardien a refusé, et pourquoi."""
    with st.expander(f"Essais entre le créateur et le gardien ({len(essais)})"):
        for essai in essais:
            st.markdown(f"**Essai {essai['numero']}** : {VERDICTS.get(essai['verdict'], essai['verdict'])} "
                        f"({VERIFICATIONS.get(essai['verification'], essai['verification'])})")
            afficher_problemes(essai["problemes"])


def afficher_problemes(problemes):
    for p in problemes:
        st.markdown(f"- {propre(p['explication'])} *À corriger :* {propre(p['correction'])}")
        if p.get("source"):
            afficher_source(p["source"])


def afficher_validation(p):
    """Le point de validation humaine : on montre exactement ce qui sera écrit, et où."""
    actions = {"creer": "créera le fichier", "ajouter": "ajoutera ce texte à la fin de",
               "remplacer": "remplacera un passage de"}
    with st.container(border=True):
        st.subheader(f"À valider : {propre(p['titre'])}")
        st.markdown(f"Valider {actions[p['mode']]} `{p['fichier']}`.")
        st.markdown(f"**Pourquoi :** {propre(p['justification'])}")
        for source in (memoire.etat.cible(p["cible"]) or {}).get("sources", []):
            afficher_source(source)

        afficher_avis_du_gardien(p)
        for avertissement in p["avertissements"]:
            st.warning(propre(avertissement))
        if p["difficulte"]:
            st.markdown(f"**Difficulté calculée :** {p['difficulte']['difficulte']} ({p['difficulte']['xp']} XP, "
                        f"{p['difficulte']['xp_ajuste']} XP ajustés au nombre de monstres)")
        if p["mode"] == "remplacer":
            st.markdown("**Passage actuel**")
            st.text(p["ancien"])

        else:
            st.caption("Le titre est ajouté au-dessus du texte.")
        contenu = st.text_area("Texte à écrire (modifiable)", p["contenu"], height="content", key=f"contenu_{p['id']}")
        raison = st.text_input("Si vous refusez, pourquoi ?", key=f"raison_{p['id']}").strip()
        modifie = contenu != p["contenu"]
        col_valider, col_refuser = st.columns(2)
        if col_valider.button("Valider ma version" if modifie else "Valider", type="primary", width="stretch"):
            if modifie:
                repondre({"decision": "modifier", "contenu": contenu}, f"Je valide ma version de « {propre(p['titre'])} ».")
            else:
                repondre({"decision": "valider"}, f"Je valide « {propre(p['titre'])} ».")
            st.rerun()
        if col_refuser.button("Refuser", width="stretch"):
            if raison:
                repondre({"decision": "refuser", "raison": raison},
                         f"Je refuse « {propre(p['titre'])} » : {propre(raison)}")
                st.rerun()
            st.error("Écrivez la raison du refus : les agents en tiennent compte pour la suite.")


# --- Page -------------------------------------------------------------------------------

st.title("Préparer la prochaine séance")
if simule:
    st.warning("Agents simulés : les réponses et les tokens sont fictifs, rien n'est écrit dans les notes.")
probleme = None if simule else llm.verifier_configuration()
if probleme:
    st.error(probleme)

colonne_fil, colonne_panneau = st.columns([5, 4], gap="large")
with colonne_panneau:
    panneau = Panneau(memoire.traces, fichier_traces(memoire.etat) if memoire.etat and not simule else None)
traces.definir_ecouteur(panneau.recevoir)

with colonne_fil:
    if not memoire.fil:
        st.markdown("Dites ce que vous voulez préparer. Exemple : *les joueurs vont sûrement aller dans "
                    "la forêt, prépare-moi quelque chose*.")
    for message in memoire.fil:
        with st.chat_message(message["role"]):
            st.markdown(message["texte"])

    if occupe:
        st.button("Arrêter", on_click=arreter, icon=":material/stop_circle:")
        with st.status("Les agents travaillent...", expanded=True) as boite:
            panneau.boite_etapes = boite
            travail, memoire.travail = memoire.travail, None  # vidé avant : recharger la page ne relance rien
            try:
                memoire.etat = travail()
                annoncer_la_fin()
            except Exception as erreur:  # erreur imprévue : le détail va dans le terminal, pas chez le MJ
                traceback.print_exc()
                memoire.etat = systeme.charger(memoire.etat.campagne, memoire.etat.id)
                dire("assistant", f"Une erreur imprévue a interrompu les agents ({type(erreur).__name__}). "
                                  "Ce qui était enregistré est gardé, vous pouvez continuer.")
        st.rerun()

    etat = memoire.etat
    if etat is None:
        demande = st.chat_input("Votre demande", disabled=bool(probleme))
        if demande and demande.strip():
            dire("user", propre(demande))
            memoire.etat = systeme.demarrer(campagne, demande)
            if not simule:
                panneau.enregistrer_dans(fichier_traces(memoire.etat))
            continuer()
            st.rerun()
    elif etat.statut == "attente_mj":
        for avertissement in etat.avertissements:
            st.warning(propre(avertissement))
        for alerte in etat.alertes:
            st.warning(f"Passage suspect dans {alerte['fichier'] or 'les notes des joueurs'}, à vérifier : « {propre(alerte['texte'])} »")
        attente = etat.attente
        if attente["type"] == "question":
            afficher_questions(attente)
        elif attente["type"] == "choix":
            afficher_choix(attente)
        else:
            afficher_validation(etat.proposition(attente["proposition_id"]))
    elif etat.statut in ("en_cours", "arrete"):
        st.button("Continuer la préparation", on_click=continuer, type="primary", disabled=bool(probleme))
