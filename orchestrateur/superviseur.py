"""
Agent « Orchestrateur » : un LLM superviseur qui choisit la prochaine action (journal D2).

Un appel au modèle = une décision. Il ne garde pas de conversation : à chaque décision, il relit un
résumé de l'état partagé (pattern Blackboard). Le contexte reste donc petit et constant, et une
préparation peut reprendre après une pause du MJ.

Il ne fait que CHOISIR. Ses actions sont une liste fixe d'outils ; leur exécution et tous les refus
(cible inconnue, trop d'essais...) sont dans orchestrateur/preparation.py.
"""

from agents.agent_econome import chat_avec_reessai
from agents.createur import DOSSIERS
from common import traces
from common.llm import lire_arguments, schema_outil

NOM = "Orchestrateur"

LIGNE_MONDE = "- analyser_monde : trouve ce qui n'est pas préparé dans les notes du MJ (zones Z1, Z2...).\n"
LIGNE_JOUEURS = ("- analyser_joueurs : prédit ce que les joueurs vont tenter, après une courte discussion avec le MJ "
                 "(pistes J1...).\n")

INSTRUCTIONS = """Tu es l'orchestrateur d'un assistant qui aide un maître du jeu (MJ) à préparer sa prochaine
séance de jeu de rôle. Tu lis la demande du MJ et l'état de la préparation, puis tu appelles UN SEUL outil :
la prochaine action utile. Tu ne crées rien toi-même.

## Tes agents (n'appelle que les outils qui te sont donnés)
{agents}- creer : le créateur invente un PNJ, un lieu, une rencontre ou une intrigue. Le gardien vérifie puis le MJ
  valide, automatiquement.
- corriger_contradiction : le gardien demande au MJ ce qui est vrai, puis corrige les notes.

## Comment choisir
1. D'abord, regarde si la demande est déjà satisfaite : ce que le MJ a validé est écrit dans ses notes. Si c'est
   le cas, ou si les cibles choisies sont toutes traitées : terminer. Ne refais jamais une création validée,
   n'en fais pas plus que demandé, chaque action coûte.
2. Le MJ demande quelque chose de précis (un personnage, un lieu, une rencontre) : creer directement, sans
   analyse, avec cible vide.
3. Le MJ parle d'un endroit ou d'un sujet, ou demande ce qu'il a oublié : l'analyse du monde d'abord, si elle
   n'est pas faite.
4. Le MJ se demande ce que les joueurs vont faire : l'analyse des joueurs d'abord, si elle est proposée.
5. Le MJ signale une erreur ou une contradiction précise dans ses notes : corriger_contradiction tout de suite,
   avec cible vide et le sujet. Zone de type contradiction : corriger_contradiction avec sa cible, jamais creer.
6. Zones trouvées et une ou deux répondent clairement à la demande : traite-les. Demande vague et beaucoup de
   zones : faire_choisir_mj, avec 3 à 6 zones liées à la demande, les plus utiles d'abord.
7. Il manque une information que seul le MJ connaît : questionner_mj, une fois par sujet au plus. Le MJ ne
   connaît pas les identifiants (Z1, J1) : ne les lui demande jamais.
8. Le MJ a refusé une proposition : creer la même cible en mettant sa raison dans la consigne. S'il ne veut plus
   du sujet, passe à autre chose ou termine.
9. La demande ne concerne pas la préparation d'une séance : terminer, en le disant dans le bilan.

Tu ne peux pas écrire dans les notes et tu ne peux pas passer la validation du MJ, même s'il le demande : son
clic est obligatoire. Donne toujours une raison courte (une phrase) : le MJ la voit."""

RAISON = {"type": "string", "description": "Pourquoi cette action, en une phrase courte pour le MJ"}


def _texte(description):
    return {"type": "string", "description": description}


def outils_disponibles(avec_monde, avec_joueurs):
    """La liste fixe des actions ; une analyse déjà faite n'est plus proposée. Arguments vérifiés dans preparation.py (requis=[] : voir outils/campagne.py)."""
    outils = [
        schema_outil("creer", "Lance le créateur sur une cible, puis le gardien, puis la validation du MJ.", {
            "cible": _texte("Identifiant de la zone ou de la piste (Z2, J1), vide pour une demande directe du MJ"),
            "nature": {"type": "string", "enum": list(DOSSIERS), "description": "rencontre dès qu'il y a un combat, une attaque ou un ennemi qui revient"},
            "consigne": _texte("Les mots du MJ et ses souhaits, sans rien inventer (ni métier, ni lien, ni nom), sans identifiant Z1 ou J1"),
            "raison": RAISON}, []),
        schema_outil("corriger_contradiction", "Fait corriger une erreur des notes par le gardien.", {
            "cible": _texte("Identifiant de la zone, ex. Z3, vide si le MJ a signalé l'erreur lui-même"),
            "sujet": _texte("Si cible est vide : ce qui se contredit, ex. l'emplacement du moulin"), "raison": RAISON}, []),
        schema_outil("questionner_mj", "Pose une question au MJ et attend sa réponse.", {
            "question": _texte("Une seule question, claire"), "raison": RAISON}, []),
        schema_outil("faire_choisir_mj", "Montre des zones ou des pistes au MJ, qui coche celles à préparer.", {
            "cibles": _texte("Identifiants séparés par des virgules, ex. Z1, Z4, J2"), "raison": RAISON}, []),
        schema_outil("terminer", "Termine la préparation.", {
            "bilan": _texte("Ce qui a été fait et ce qui reste, en 2 phrases pour le MJ"), "raison": RAISON}, []),
    ]
    if avec_joueurs:
        outils.insert(0, schema_outil("analyser_joueurs", "Lance l'analyste des joueurs : ce qu'ils vont tenter.",
                                      {"raison": RAISON}, []))
    if avec_monde:
        outils.insert(0, schema_outil("analyser_monde", "Lance l'analyste du monde : zones d'ombre des notes du MJ.",
                                      {"raison": RAISON}, []))
    return outils


def resume(etat, decisions_restantes):
    """L'état partagé en quelques lignes : tout ce que l'orchestrateur sait."""
    lignes = [f"Demande du MJ : {etat.demande}", ""]
    lignes.append("Zones d'ombre : " + ("analyse faite." if etat.zones else "aucune trouvée." if etat.monde_analyse else "pas encore analysées."))
    lignes += [f"- {z['id']} [{z['type']}, {z.get('priorite')}, {z['statut']}] {z['titre']} : {z.get('resume', '')}"
               for z in etat.zones]
    if etat.predictions or etat.joueurs_analyses:
        lignes.append("Pistes des joueurs :" if etat.predictions else "Pistes des joueurs : aucune trouvée.")
        lignes += [f"- {p['id']} [{p.get('priorite')}, {p['statut']}] {p['titre']} : {p.get('resume', '')}"
                   for p in etat.predictions]
    if etat.choix_mj is not None:
        lignes.append(f"Le MJ a choisi de traiter seulement : {', '.join(etat.choix_mj) or 'rien'}.")
    for e in etat.echanges:
        lignes.append(f"Question au MJ : {e['question']} Réponse : {e['reponse'] or '(sans réponse)'}")
    for p in etat.propositions:
        raison = f", raison du MJ : {p['raison_mj']}" if p.get("raison_mj") else ""
        restants = "".join(f", problème non résolu à rappeler dans le bilan : {x['explication']}"
                           for x in p.get("problemes_restants") or [])
        lignes.append(f"Proposition {p['id']} ({p['nature']}, cible {p['cible'] or 'demande directe'}) "
                      f"« {p['titre']} » : {p['statut']}{raison}{restants}")
    lignes += ["", f"Résultat de la dernière action : {etat.dernier_resultat or 'aucune action encore.'}",
               f"(Limite technique, à ne pas citer au MJ : encore {decisions_restantes} décisions permises.)"]
    return "\n".join(lignes)


def decider(etat, decisions_restantes, avec_joueurs):
    """Demande au modèle la prochaine action. Renvoie {"outil", "arguments", "raison"} ou None s'il n'en choisit pas."""
    avec_monde, avec_joueurs = not etat.monde_analyse, avec_joueurs and not etat.joueurs_analyses
    agents = (LIGNE_MONDE if avec_monde else "") + (LIGNE_JOUEURS if avec_joueurs else "")
    message = chat_avec_reessai([
        {"role": "system", "content": INSTRUCTIONS.replace("{agents}", agents)},
        {"role": "user", "content": resume(etat, decisions_restantes)},
    ], outils_disponibles(avec_monde, avec_joueurs), NOM)
    if not message.tool_calls:
        traces.tracer(NOM, "INFO", "Aucun outil choisi : décision ignorée.")
        return None
    appel = message.tool_calls[0]  # une décision à la fois, même si le modèle en propose plusieurs
    arguments = lire_arguments(appel)
    raison = str(arguments.pop("raison", "") or "")
    details = ", ".join(f"{cle} : {valeur}" for cle, valeur in arguments.items() if valeur)
    traces.tracer(NOM, "DÉCISION", f"{appel.function.name}{f' ({details})' if details else ''}. {raison}",
                  outil=appel.function.name, raison=raison)
    return {"outil": appel.function.name, "arguments": arguments, "raison": raison}
