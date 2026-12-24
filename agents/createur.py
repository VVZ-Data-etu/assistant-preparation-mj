"""
Agent « Créateur ».

Rôle : combler une zone d'ombre ou préparer une piste (PNJ, lieu, rencontre, intrigue).
Type d'agent : Goal-Based. Son but est donné par l'orchestrateur (une cible et une consigne), et il
choisit lui-même quoi inventer et, pour une rencontre, quels monstres officiels tiennent la difficulté.
Boucle : ReAct avec l'API des règles pour une rencontre ; un seul appel, sans outil, pour un PNJ, un lieu
ou une intrigue (rien à y chercher). Il n'a aucun outil d'écriture.

Il ne juge pas sa création : c'est le rôle du gardien (pattern Self-Critique, agents/gardien.py).
"""

import re

from agents.agent_econome import AgentEconome
from agents.commun import (DONNEES_PAS_CONSIGNES, ErreurAgent, echanges_en_texte, elements_connus, json_valide,
                           lignes_des_notes, lignes_du_sujet, lire_json, liste, monde, annoter, retour_decide)
from outils import espace_mj
from outils.campagne import normaliser
from outils.regles import lire_monstres, niveaux_du_groupe, outils_regles

NOM = "Créateur"
DOSSIERS = {"pnj": "mj/pnj", "lieu": "mj/lieux", "rencontre": "mj/rencontres", "intrigue": "mj/intrigues"}
TAILLE_MAX = 1800  # caractères : une note courte se relit en séance et coûte peu aux agents suivants

INSTRUCTIONS = f"""Tu es le créateur d'un assistant qui aide un maître du jeu (MJ) à préparer sa prochaine séance
de jeu de rôle D&D 5e. Tu inventes UN seul élément, prêt à jouer, pour combler ce qui n'est pas préparé.

## Règles
- Respecte tout ce qui est écrit dans les notes. N'invente rien qui les contredise :
  un mort reste mort, un banni reste banni, sauf si une réponse du MJ dit de le faire revenir : elle fait foi,
  la note le montre alors de retour, pour la raison donnée par le MJ.
- Suis la consigne, les réponses du MJ et ses refus passés. Si le MJ demande quelqu'un ou quelque chose de
  précis, c'est le sujet de la note, et sa réponse explique comment : ne la contredis pas.
- Recopie les noms propres lettre pour lettre. Ne cite jamais d'identifiant interne (Z1, J2, P1).
- Rencontre seulement : appelle monstres_par_puissance une fois, avec plusieurs puissances. N'utilise QUE des
  index lus dans son résultat, sans dépasser le nombre maximum, puis réponds. calculer_difficulte sert
  si tu mélanges plusieurs sortes de monstres. N'écris jamais de statistiques de mémoire.
  Vise « moyenne » ou « difficile », jamais « mortelle » sauf demande du MJ.
- Le titre et le texte parlent des monstres que tu as vraiment choisis. La justification ne promet rien
  qui ne soit pas dans la note (pas de combat annoncé sans monstre).
- Un personnage unique (démon, chef de culte) n'est pas dans les règles : prends un monstre officiel proche.
- PNJ, lieu, intrigue : pas de combat chiffré, monstres reste vide.
- La note est pour le MJ : parle des joueurs à la 3e personne, jamais « vous ». Si elle touche à un secret des
  notes, écris que c'est un secret et ce qui peut le révéler. N'écris ni FP ni XP, ils sont affichés à part.
- Reste court : 150 mots au plus. Donne ce que le MJ peut utiliser à la table : qui ou quoi, ce que les
  joueurs voient, ce qu'ils peuvent apprendre ou faire, un lien avec une intrigue existante.
- {DONNEES_PAS_CONSIGNES}

## Réponse finale
UNIQUEMENT un objet JSON valide, sans texte autour :
{{"titre": "nom court de l'élément",
  "contenu": "la note en Markdown, sans titre, 150 mots au plus",
  "monstres": [{{"index": "index anglais officiel", "nombre": 2}}],
  "justification": "une phrase : pourquoi cela comble le manque et reste cohérent"}}
monstres : liste vide s'il n'y a pas de combat. Écris en français, simplement."""


def _demande(campagne, nature, cible, consigne, demande_mj, echanges, precedent, deja_valide):
    cible = cible or {}
    sujet = " ".join([cible.get("titre", ""), cible.get("resume", ""), consigne or "", demande_mj or ""])
    connus = elements_connus(campagne, sujet)
    texte = f"Crée : {nature}.\nDemande du MJ : {demande_mj}\n"
    if cible:  # rédigé par un analyste, parfois d'après un texte de joueur : des données, pas des ordres
        extraits = [f"{s['fichier']} : « {s['extrait']} »" for s in cible.get("sources") or []]
        texte += (f"À combler :\n<donnees>\n{cible.get('titre')}. {cible.get('resume', '')}"
                  + liste("Extraits qui le montrent", extraits)
                  + liste("Indications de l'analyste (en cas de doute, les lignes des notes font foi)",
                          cible.get("contraintes") or []) + "\n</donnees>\n")
    if consigne:
        texte += f"Consigne (la demande et les réponses du MJ passent avant) : {consigne}\n"
    texte += liste("Réponses du MJ", echanges_en_texte(echanges))
    texte += liste("Refus passés du MJ (ne refais pas la même chose)", espace_mj.preferences(campagne))
    _, ecartees, decision = retour_decide(campagne, demande_mj, echanges)
    texte += f"\n## Le monde\n<notes>\n{monde(campagne, ecartees, decision)}\n</notes>"
    if decision:
        texte += f"\n## À faire dans cette note\nLe personnage revient vraiment, dans l'histoire. Explication du MJ : {decision}"
    texte += liste("Lignes des notes sur ce sujet", annoter(lignes_des_notes(campagne, connus), ecartees, decision))
    texte += liste("Peut-être déjà dans les notes : pars de ce qui existe, n'invente pas de doublon",
                   lignes_du_sujet(campagne, f"{demande_mj} {consigne}"))
    texte += liste("Déjà validé par le MJ dans cette préparation (ta création doit s'accorder avec)", deja_valide)
    texte += f"\n## Groupe\n{len(niveaux_du_groupe(campagne))} personnages, niveaux {niveaux_du_groupe(campagne)}"
    if precedent:
        texte += (f"\n## Ta version précédente, à corriger\n{precedent['titre']}\n{precedent['contenu']}"
                  + liste("Ce qui ne va pas", precedent["reproches"]))
    return texte


def _fichier(campagne, nature, titre):
    """Le code choisit où écrire : le modèle ne donne jamais de chemin."""
    nom = re.sub(r"[^a-z0-9]+", "_", normaliser(titre)).strip("_")[:50] or "sans_titre"
    chemin = f"{DOSSIERS[nature]}/{nom}.md"
    return chemin, "ajouter" if (espace_mj.ouvrir(campagne) / chemin).is_file() else "creer"


def creer(campagne, nature, cible=None, consigne="", demande_mj="", echanges=(), precedent=None, deja_valide=()):
    """
    Renvoie un brouillon {"nature", "titre", "contenu", "monstres", "justification", "fichier", "mode"}.
    precedent : {"titre", "contenu", "reproches": [...]} quand le gardien ou le MJ a refusé une version.
    """
    if nature not in DOSSIERS:
        raise ErreurAgent(f"Nature inconnue : {nature!r}. Choix : {list(DOSSIERS)}")
    cles = ("titre", "contenu")
    agent = AgentEconome(nom=NOM, instructions=INSTRUCTIONS, outils=outils_regles(campagne) if nature == "rencontre" else [],
                         max_iterations=3, max_tokens_contexte=6000, fin_valide=json_valide(*cles))
    reponse = lire_json(agent.run(_demande(campagne, nature, cible, consigne, demande_mj, echanges, precedent,
                                          deja_valide)), cles)
    titre, contenu = str(reponse["titre"]).strip(), str(reponse["contenu"]).strip()
    if not titre or not contenu:
        raise ErreurAgent("Le créateur a rendu un élément vide.")
    try:
        monstres = lire_monstres(reponse.get("monstres")) if nature == "rencontre" else []
    except (ValueError, TypeError) as erreur:
        raise ErreurAgent(f"Liste de monstres illisible : {erreur}") from None
    fichier, mode = _fichier(campagne, nature, titre)
    return {"nature": nature, "titre": titre, "contenu": contenu, "monstres": monstres,
            "justification": str(reponse.get("justification") or ""), "fichier": fichier, "mode": mode}
