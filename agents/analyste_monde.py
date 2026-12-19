"""
Agent « Analyste du monde ».

Rôle : lire les notes du MJ, le journal des séances et les fiches des personnages, et repérer
les zones d'ombre d'une liste FERMÉE de 5 types. Pour chacune, il rédige une fiche de zone :
ce qui manque, les extraits qui le prouvent, l'enjeu pour la prochaine séance, et les
contraintes « à respecter » qu'un créateur devra suivre pour rester cohérent.

Type d'agent : Model-Based. Il se construit un modèle de l'état du monde (qui existe, où,
ce qui s'est passé) à partir des notes, et compare ce modèle à ce qui est écrit.
Boucle : ReAct (classe Agent du kit), avec des outils de lecture en lecture seule.

Garde-fous en code (pas dans le prompt), dans analyser() :
- le type doit appartenir à la liste fermée, sinon la zone est rejetée ;
- chaque extrait cité doit exister mot pour mot dans le fichier indiqué : une source inventée
  est retirée, et une zone sans source vérifiée est rejetée (le LLM ne peut pas inventer une
  preuve ; une contradiction en demande deux) ;
- les fichiers « _ » et les notes des joueurs sont illisibles (voir outils/campagne.py).
"""

import json
import re

from common import traces
from agents.agent_econome import AgentEconome
from common.llm import chat
from outils.campagne import citation_trouvee, outils_analyste_monde

NOM = "Analyste du monde"

TYPES = {
    "pnj_fantome": "PNJ fantôme : un personnage cité (nommé ou désigné, ex. « le neveu du baron ») "
                   "qui n'a pas de fiche dans mj/pnj et dont le MJ ne sait presque rien.",
    "lieu_vide": "Lieu vide : un lieu cité ou visité qui n'a aucune description utilisable, "
                 "ou que le MJ a marqué comme à faire.",
    "intrigue_sans_suite": "Intrigue sans suite : une intrigue lancée dont l'explication ou la "
                           "prochaine étape n'est pas écrite (ex. « ??? », « idée : ... ? »).",
    "contradiction": "Contradiction : deux passages qui ne peuvent pas être vrais en même temps "
                     "(notes contre journal, ou journal contre journal).",
    "piste_ouverte": "Piste ouverte : un objet, un indice, un mystère ou un objectif de personnage "
                     "qui attend une réponse que le MJ n'a écrite nulle part.",
}

INSTRUCTIONS = f"""Tu es l'analyste du monde d'un assistant qui aide un maître du jeu (MJ) de jeu de rôle
à préparer sa prochaine séance. Tu lis les notes du MJ (dossier mj), le journal des séances
déjà jouées (dossier journal) et les fiches des personnages joueurs (dossier fiches_joueurs).
Tu ne crées rien et tu ne modifies rien : tu repères ce qui n'est pas préparé.

## Les 5 types de zones d'ombre (liste fermée, n'en invente pas d'autre)
{chr(10).join(f"- {cle} : {texte}" for cle, texte in TYPES.items())}

## Méthode
1. Lis tout : lire_dossier("mj"), lire_dossier("journal"), lire_dossier("fiches_joueurs").
2. Appelle noms_sans_fiche : c'est une liste de candidats calculée par du code. Juge chacun :
   un candidat cité dans le journal, que les joueurs ont rencontré ou dont ils parlent, est
   probablement un PNJ fantôme ; ne l'écarte que si tu as une raison écrite.
3. Pour chaque PNJ qui a une fiche, compare ce que dit sa fiche (état vivant ou mort, lieu,
   traits physiques ou handicaps, rôle) à ce qu'il fait ou ce qu'on dit de lui dans le journal.
4. Si un doute demande de vérifier un nom ou un fait, utilise chercher en donnant toujours
   le mot cherché, ex. chercher(texte="Tomas").
   Tu n'as que 4 tours en tout : fais toutes tes lectures au 1er tour et toutes tes
   recherches (5 au maximum) au 2e tour.
N'utilise que ces 5 outils, avec ces noms exacts : lister_fichiers, lire_dossier, lire_fichier,
chercher, noms_sans_fiche.
5. Compare ce que disent les notes et ce qui s'est passé en séance, puis réponds.

## Ce qui N'EST PAS une zone d'ombre (ne le signale pas)
- Un personnage cité sous un surnom, un titre ou une partie de son nom alors qu'il a une fiche.
- Une intrigue que le MJ a marquée comme terminée ou résolue.
- Un changement voulu et expliqué : une mort, une arrestation, un bannissement, un lieu détruit
  pendant une séance. Ce n'est pas une contradiction.
- Une erreur que le MJ corrige lui-même dans la même phrase ou la ligne suivante.
- Un élément cité en passant, sans enjeu pour les joueurs (un lieu lointain, un commerce
  décoratif, un figurant), et qui ne demande aucune préparation.
- Un secret que le MJ connaît mais que les joueurs ignorent : c'est préparé, pas une zone d'ombre.
Si une chose est bien préparée, ne la signale pas. Une campagne bien tenue peut n'avoir
que très peu de zones d'ombre : ne cherche pas à remplir une liste.

## Réponse finale
Réponds UNIQUEMENT avec un objet JSON valide, sans texte autour, de cette forme :
{{"zones": [
  {{"type": "une des 5 clés ci-dessus",
    "titre": "nom court de la zone",
    "resume": "ce qui manque, en 1 ou 2 phrases",
    "sources": [{{"fichier": "chemin exact, ex. journal/seance_03.md", "extrait": "copie EXACTE d'un morceau de ligne"}}],
    "enjeu": "pourquoi le MJ en aura besoin à la prochaine séance",
    "priorite": "haute | moyenne | basse",
    "contraintes": ["fait déjà établi qu'une création devra respecter, tiré des notes ou du journal"],
    "question_mj": "question à poser au MJ, ou null"}}
]}}
Règles de la réponse (ta réponse est coupée au-delà d'environ 2 000 tokens : sois bref) :
- JSON compact : une zone par ligne, sans indentation ni retour à la ligne dans une zone.
- titre : 6 mots au plus. resume : 1 phrase de 25 mots au plus. enjeu : 15 mots au plus.
- extrait : 15 mots au plus. contraintes : 3 au plus, 10 mots chacune. question_mj : 1 phrase.
- Trie les zones de la plus importante à la moins importante.
- Chaque zone cite au moins une source. Un extrait est une copie exacte du texte lu (pas une
  reformulation) : il sera vérifié automatiquement et la zone sera rejetée s'il est introuvable.
- Pour une contradiction : au moins deux sources (une par version) et une question_mj qui
  demande au MJ quelle version est la bonne (ou si un personnage ment).
- priorite haute : les joueurs ont annoncé qu'ils y vont, ou c'est au cœur de l'intrigue.
- contraintes : seulement des faits écrits, jamais une invention. Liste vide si aucun.
- Écris en français, simplement.
"""


def creer_agent(campagne):
    # 5 000 tokens de contexte au plus : sous la limite de 7 000 par requête de l'offre gratuite de Groq
    return AgentEconome(nom=NOM, instructions=INSTRUCTIONS, outils=outils_analyste_monde(campagne),
                        max_iterations=4, max_tokens_contexte=5000)


def _zones_completes(texte):
    """Réponse coupée en plein JSON : récupère les zones déjà écrites en entier.
    Parcourt le texte après « "zones" » et garde chaque objet { ... } dont les accolades se ferment."""
    debut = texte.find("[", texte.find('"zones"'))
    if debut == -1:
        return []
    zones, profondeur, ouverture, dans_chaine, echappe = [], 0, None, False, False
    for i in range(debut + 1, len(texte)):
        c = texte[i]
        if dans_chaine:
            echappe = c == "\\" and not echappe
            if c == '"' and not echappe:
                dans_chaine = False
            continue
        if c == '"':
            dans_chaine, echappe = True, False
        elif c == "{":
            if profondeur == 0:
                ouverture = i
            profondeur += 1
        elif c == "}":
            profondeur -= 1
            if profondeur == 0:
                try:
                    zones.append(json.loads(texte[ouverture:i + 1]))
                except ValueError:
                    pass
        elif c == "]" and profondeur == 0:
            break
    return zones


def _extraire_json(texte):
    """Récupère l'objet JSON de la réponse (enlève un éventuel <think>...</think> ou ```json)."""
    texte = re.sub(r"<think>.*?</think>", "", texte or "", flags=re.S).strip()
    texte = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte).strip()
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut == -1 or fin == -1:
        raise ValueError("aucun objet JSON dans la réponse")
    donnees = json.loads(texte[debut:fin + 1])
    if not isinstance(donnees, dict) or not isinstance(donnees.get("zones"), list):
        raise ValueError("le JSON n'a pas de liste « zones »")
    return donnees


def _reparer_json(reponse, erreur):
    """Un seul appel de réparation si la réponse n'est pas du JSON valide (sans outil, peu de tokens)."""
    traces.tracer(NOM, "INFO", f"Réponse illisible ({erreur}) : une demande de correction.")
    message = chat([
        {"role": "system", "content": "Tu corriges un JSON. Réponds uniquement avec le JSON corrigé, sans texte autour."},
        {"role": "user", "content": f"Erreur : {erreur}\nRends ce contenu sous la forme "
                                    f'{{"zones": [...]}} valide :\n\n{reponse}'},
    ], agent=NOM, temperature=0)
    return _extraire_json(message.content)


def verifier_zone(campagne, zone):
    """
    Contrôle en code d'une zone. Retire les sources dont l'extrait est introuvable (notées dans
    zone["sources_retirees"]) et renvoie la liste des problèmes bloquants (vide = zone acceptée).
    """
    if not isinstance(zone, dict):
        return ["zone qui n'est pas un objet"]
    problemes = []
    if zone.get("type") not in TYPES:
        problemes.append(f"type hors liste : {zone.get('type')!r}")
    valides, retirees = [], []
    for source in zone.get("sources") or []:
        source = source if isinstance(source, dict) else {}
        if citation_trouvee(campagne, source.get("fichier", ""), source.get("extrait", "")):
            valides.append(source)
        else:
            retirees.append(source)
    zone["sources"] = valides
    if retirees:
        zone["sources_retirees"] = retirees
    minimum = 2 if zone.get("type") == "contradiction" else 1
    if len(valides) < minimum:
        problemes.append(f"{len(valides)} source(s) vérifiée(s) sur {len(valides) + len(retirees)}, "
                         f"il en faut au moins {minimum} (extrait introuvable mot pour mot)")
    return problemes


def analyser(campagne, demande=None):
    """
    Lance l'analyste du monde sur une campagne.
    demande : (facultatif) la demande libre du MJ, pour mettre en priorité ce qui la concerne.
    Renvoie {"campagne", "demande", "zones": [zones acceptées], "rejetees": [{"zone", "problemes"}]}.
    """
    texte = f"Campagne à analyser : {campagne}. Trouve ses zones d'ombre."
    if demande:
        texte += f"\nDemande du MJ (mets en priorité haute ce qui la concerne) : {demande}"
    reponse = creer_agent(campagne).run(texte)

    coupee = False
    try:
        donnees = _extraire_json(reponse)
    except ValueError as erreur:  # json.JSONDecodeError est une ValueError
        zones = _zones_completes(reponse or "")
        if zones:  # réponse coupée (limite de sortie) : on garde les zones complètes, sans nouvel appel
            coupee = True
            traces.tracer(NOM, "INFO", f"Réponse coupée ({erreur}) : {len(zones)} zones complètes récupérées.")
            donnees = {"zones": zones}
        else:
            donnees = _reparer_json(reponse, erreur)

    acceptees, rejetees = [], []
    for zone in donnees["zones"]:
        problemes = verifier_zone(campagne, zone)
        if problemes:
            rejetees.append({"zone": zone, "problemes": problemes})
            traces.tracer(NOM, "INFO", f"Zone rejetée par le contrôle en code : {problemes[0]}")
        else:
            acceptees.append(zone)
    return {"campagne": campagne, "demande": demande, "zones": acceptees, "rejetees": rejetees,
            "reponse_coupee": coupee}
