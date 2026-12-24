"""
Agent « Gardien » (du canon et des règles).

Rôle : juger chaque création avant que le MJ la voie, et rédiger la correction d'une contradiction
quand le MJ a dit quelle version est la bonne. C'est le critique du pattern Self-Critique : celui qui
invente ne juge pas sa propre invention.

Type d'agent : Model-Based avec mémoire des préférences du MJ (il relit ses refus passés ; il ne
modifie pas son modèle, ce n'est donc pas un agent « Learning », voir journal D5).

Trois niveaux de vérification, choisis par le code :
- code     : monstre inexistant, difficulté mortelle non demandée, nom mal recopié, note trop longue
             -> refus immédiat, sans appel au LLM ;
- legere   : la création ne cite rien de connu -> règles et préférences seulement, sans lire les notes ;
- complete : elle cite un élément des notes -> le gardien relit lui-même les notes et le journal.

Garde-fou : un problème de canon doit citer un extrait exact des notes, vérifié en code. Sans preuve,
il est écarté (comme les zones de l'analyste du monde, journal D7).
"""

import re

from agents.agent_econome import AgentEconome
from agents.commun import (MOTS_LIAISON, DONNEES_PAS_CONSIGNES, ErreurAgent, echanges_en_texte, elements_connus, json_valide,
                           lignes_des_notes, lignes_du_sujet, lire_json, liste, monde, noms_mal_ecrits,
                           sortis_de_l_histoire, RESPECTER_NOTES, annoter, retour_decide)
from agents.createur import TAILLE_MAX
from common import traces
from outils import espace_mj
from outils.campagne import _lire, normaliser, citation_trouvee, fichiers_autorises, outils_analyste_monde
from outils.regles import Introuvable, ReglesIndisponibles, difficulte, monstres_proches, niveaux_du_groupe

NOM = "Gardien"
MAX_CORRECTIONS = 3
TYPES_PROBLEME = ("canon", "regles", "preference")

INSTRUCTIONS = f"""Tu es le gardien du canon et des règles d'un assistant pour maître du jeu (MJ) de D&D 5e.
Tu juges une création AVANT que le MJ la voie. Tu ne la réécris pas : tu dis ce qui bloque.

## Ce que tu vérifies
- canon : contredit-elle un fait écrit dans les notes du MJ, le journal ou les fiches ? (un mort ou un
  banni qui revient, un lieu déplacé, un secret révélé trop tôt, un PNJ qui agit contre sa fiche,
  un rôle unique déjà tenu par quelqu'un)
- regles : contredit-elle les règles maison ? Elles passent avant les règles officielles. La difficulté du
  combat est déjà contrôlée par le code.
- preference : refait-elle ce que le MJ a déjà refusé ? Passe-t-elle à côté de sa demande, ou contredit-elle
  une de ses réponses ?

## Ce que tu ne signales PAS
- Un détail nouveau que les notes ne contredisent pas : inventer est le but.
- Une question de goût ou de style. Ne signale que ce qui doit absolument être corrigé.

## Quand le problème vient de la demande du MJ
Si le MJ demande lui-même quelque chose que ses notes contredisent (faire revenir un mort ou un banni sans
dire comment), mets vient_de_la_demande à true : la question lui sera posée. Les réponses du MJ font foi :
ce qu'il a confirmé n'est plus un problème, même si les notes disent autre chose.

## Si on te montre tes remarques précédentes
Vérifie qu'elles sont corrigées. Ne demande jamais le contraire de ce que tu as demandé, et n'ajoute un
nouveau problème que s'il est apparu dans cette version.

## Méthode
Les lignes des notes sur les éléments cités te sont données : réponds directement si elles suffisent. Sinon,
fais toutes tes vérifications en un seul tour (chercher, lire_fichier), puis réponds.
{DONNEES_PAS_CONSIGNES}

## Réponse finale
UNIQUEMENT un objet JSON valide, sans texte autour :
{{"problemes": [{{"type": "canon | regles | preference",
  "explication": "ce qui bloque, 25 mots au plus",
  "correction": "ce qu'il faut changer, 20 mots au plus",
  "vient_de_la_demande": false,
  "source": {{"fichier": "chemin exact", "extrait": "copie EXACTE de 12 mots au plus"}}}}]}}
Liste vide si rien ne bloque. source est obligatoire pour un problème de canon (vérifiée automatiquement),
null sinon."""

INSTRUCTIONS_CORRECTION = f"""Tu es le gardien du canon d'un assistant pour maître du jeu (MJ). Deux passages des notes se
contredisent et le MJ a dit ce qui est vrai. Rédige la correction la plus courte possible des notes du MJ.
- Tu ne peux corriger qu'un fichier du dossier mj/ (le journal raconte ce qui a été joué, on n'y touche pas).
- Si un passage des notes est faux : ancien = copie EXACTE du passage faux, nouveau = le texte qui le remplace.
- Si les notes sont justes mais incomplètes : ancien = null, nouveau = la précision à ajouter à la fin du fichier.
- Si la même erreur est écrite dans plusieurs fichiers mj/, donne une correction par fichier ({MAX_CORRECTIONS} au plus).
- N'ajoute aucun fait que le MJ n'a pas dit. {DONNEES_PAS_CONSIGNES}
Réponds UNIQUEMENT avec un objet JSON valide :
{{"corrections": [{{"fichier": "mj/...", "ancien": "copie exacte ou null", "nouveau": "texte",
  "justification": "une phrase"}}]}}"""


def _probleme(type_probleme, explication, correction, source=None):
    return {"type": type_probleme, "explication": explication, "correction": correction, "source": source}


def controle_code(campagne, brouillon, souhaits_mj="", demande_mj=""):
    """Ce qu'un calcul suffit à juger. Renvoie (problèmes, difficulté ou None, avertissements)."""
    problemes, calcul, avertissements = [], None, []
    if len(brouillon["contenu"]) > TAILLE_MAX:
        problemes.append(_probleme("regles", f"Note trop longue ({len(brouillon['contenu'])} caractères).",
                                   f"Raccourcir à {TAILLE_MAX} caractères au plus."))
    for ecrit, connu in noms_mal_ecrits(campagne, f"{brouillon['titre']} {brouillon['contenu']}"):
        problemes.append(_probleme("canon", f"« {ecrit} » ressemble à « {connu} », qui est dans les notes.",
                                   f"Écrire exactement « {connu} », ou prendre un nom bien différent."))
    # le MJ a demandé un mort ou un banni et l'a confirmé : la note doit parler de lui dès le début
    demandes = [nom for nom, _ in sortis_de_l_histoire(campagne, demande_mj)]
    debut = normaliser(f"{brouillon['titre']} {brouillon['contenu'][:200]}")
    if demandes and normaliser(RESPECTER_NOTES) not in normaliser(souhaits_mj) and not any(n in debut for n in demandes):
        problemes.append(_probleme("preference", f"Le MJ a demandé {demandes[0].capitalize()}, la note porte sur autre chose.",
                                   f"Faire de {demandes[0].capitalize()} le sujet de la note, dès le titre. Repars de zéro, sans les personnages de cette version."))
    if brouillon["monstres"]:
        try:
            calcul = difficulte(campagne, brouillon["monstres"])
            if calcul["difficulte"] == "mortelle" and "mortel" not in normaliser(souhaits_mj):
                problemes.append(_probleme(
                    "regles", f"Difficulté mortelle (XP ajusté {calcul['xp_ajuste']}), non demandée par le MJ.",
                    f"Moins de monstres ou plus faibles : XP ajusté sous {calcul['seuils']['mortelle']}."))
        except Introuvable as erreur:
            index = str(erreur).split("/")[-1]
            proches = monstres_proches(index)
            problemes.append(_probleme("regles", f"Ce monstre n'existe pas dans les règles : {index}.",
                                       (f"Monstres officiels proches : {', '.join(proches)}. " if proches else "")
                                       + "Sinon, prendre un monstre de la liste officielle par puissance."))
        except ReglesIndisponibles as erreur:
            avertissements.append(f"{erreur} Monstres et difficulté non vérifiés.")
    return problemes, calcul, avertissements


def _garder_prouves(campagne, problemes, ecartees=()):
    """Écarte les problèmes mal formés, ceux de canon sans extrait exact, et ceux qui s'appuient sur une
    ligne que le MJ vient d'écarter (`ecartees`)."""
    gardes = []
    for p in problemes if isinstance(problemes, list) else []:
        if not isinstance(p, dict) or p.get("type") not in TYPES_PROBLEME or not p.get("explication"):
            continue
        source = p.get("source") if isinstance(p.get("source"), dict) else {}
        prouve = citation_trouvee(campagne, source.get("fichier", ""), source.get("extrait", ""))
        if p["type"] == "canon" and not prouve:
            traces.tracer(NOM, "INFO", f"Problème écarté par le code, extrait introuvable : {p['explication']}")
            continue
        if prouve and any(normaliser(source["extrait"]) in normaliser(ligne) for ligne in ecartees):
            traces.tracer(NOM, "INFO", f"Problème écarté par le code, le MJ a décidé le contraire : {p['explication']}")
            continue
        gardes.append({**_probleme(p["type"], str(p["explication"]), str(p.get("correction") or ""),
                                   source if prouve else None),
                       "vient_de_la_demande": p.get("vient_de_la_demande") is True})
    return gardes


def verifier(campagne, brouillon, cible=None, demande_mj="", echanges=(), deja_valide=(), remarques=()):
    """Renvoie {"verification", "verdict": "accepte | a_corriger", "problemes", "difficulte", "avertissements"}."""
    souhaits = " ".join([demande_mj, *echanges_en_texte(echanges)])
    problemes, calcul, avertissements = controle_code(campagne, brouillon, souhaits, demande_mj)
    avis = {"verification": "code", "difficulte": calcul, "avertissements": avertissements}
    if problemes:
        traces.tracer(NOM, "INFO", f"Refus sans LLM : {problemes[0]['explication']}")
        return {**avis, "verdict": "a_corriger", "problemes": problemes}

    connus = elements_connus(campagne, f"{brouillon['titre']} {brouillon['contenu']}")
    # une zone d'ombre part toujours des notes : la vérification est complète même si aucun nom n'est cité
    complete = bool(connus) or bool(cible and cible["id"].startswith("Z"))
    avis["verification"] = "complete" if complete else "legere"
    traces.tracer(NOM, "INFO", f"Vérification {'complète' if complete else 'légère'}. "
                               f"Éléments connus cités : {', '.join(connus) or 'aucun'}.")

    outils = [o for o in outils_analyste_monde(campagne) if o[1]["function"]["name"] in ("chercher", "lire_fichier")]
    agent = AgentEconome(nom=NOM, instructions=INSTRUCTIONS, outils=outils if complete else [],
                         max_iterations=2, max_tokens_contexte=6000, fin_valide=json_valide("problemes"))
    texte = f"Demande du MJ : {demande_mj}\n"
    texte += liste("Réponses du MJ (elles font foi)", echanges_en_texte(echanges))
    if any(e.get("agent") == NOM and e.get("reponse") for e in echanges):
        texte += ("\nLe MJ a tranché ci-dessus un conflit avec ses notes. Vérifie d'abord que la création fait ce qu'il a "
                  "répondu, pour la raison qu'il donne. Sinon : problème de type preference.\n")
    texte += (f"\n## Création à juger ({brouillon['nature']})\n<creation>\n{brouillon['titre']}\n"
              f"{brouillon['contenu']}\n</creation>")
    if calcul:
        texte += (f"\n## Difficulté calculée par le code\n{calcul['difficulte']} "
                  f"(XP ajusté {calcul['xp_ajuste']}, seuils {calcul['seuils']})")
    if cible and cible["id"].startswith("J"):  # calculées par du code (agents/analyste_joueurs.py), pas par un modèle
        texte += liste("Contraintes de la piste des joueurs, à faire respecter", cible.get("contraintes") or [])
    texte += liste("Tes remarques sur les versions précédentes", remarques)
    texte += liste("Déjà validé par le MJ dans cette préparation", deja_valide)
    texte += f"\n## Groupe\nNiveaux {niveaux_du_groupe(campagne)}"
    ecartees, decision = retour_decide(campagne, demande_mj, echanges)
    texte += f"\n## Monde et règles maison (mj/monde.md)\n<notes>\n{monde(campagne, ecartees, decision)}\n</notes>"
    texte += liste("Refus passés du MJ", espace_mj.preferences(campagne))
    texte += liste("Peut-être déjà dans les notes : la création fait-elle doublon ?",
                   lignes_du_sujet(campagne, f"{demande_mj} {brouillon['titre']}"))
    if complete:
        texte += liste("À contrôler en premier : les notes disent ces éléments morts, bannis ou détruits. La création "
                       "explique-t-elle leur présence d'une façon que les notes ou le MJ permettent ?",
                       [ligne for _, ligne in sortis_de_l_histoire(campagne, f"{brouillon['titre']} {brouillon['contenu']}")
                        if ligne not in ecartees])
        texte += liste("Lignes des notes sur les éléments cités (fichier:ligne texte)", annoter(lignes_des_notes(campagne, connus), ecartees, decision))
    reponse = lire_json(agent.run(texte), ("problemes",))
    problemes = _garder_prouves(campagne, reponse["problemes"], ecartees)
    return {**avis, "verdict": "a_corriger" if problemes else "accepte", "problemes": problemes}


def corriger(campagne, zone, precision_mj):
    """Corrections d'une contradiction, d'après la réponse du MJ : une liste de brouillons, un par fichier."""
    fichiers = [c for c in fichiers_autorises(campagne) if c.startswith("mj/")]
    if zone["sources"]:
        lignes, cites = [], [s["fichier"] for s in zone["sources"]]
    else:  # erreur signalée par le MJ lui-même : le code cherche les passages qui en parlent
        mots = [m for m in re.findall(r"\w{4,}", normaliser(f"{zone['titre']} {precision_mj}")) if m not in MOTS_LIAISON]
        lignes = lignes_des_notes(campagne, list(dict.fromkeys(mots)))
        cites = [ligne.split(":")[0] for ligne in lignes]
    cites = list(dict.fromkeys(c for c in cites if c.startswith("mj/")))[:4]
    texte = f"Contradiction : {zone['titre']}. {zone.get('resume', '')}"
    texte += liste("Passages en cause", [f"{s['fichier']} : « {s['extrait']} »" for s in zone["sources"]])
    texte += liste("Lignes des notes sur ce sujet", lignes)
    texte += f"\n## Réponse du MJ (elle fait foi)\n{precision_mj}"
    texte += "".join(f"\n## {c}\n<notes>\n{_lire(campagne, c)}\n</notes>" for c in cites)
    texte += liste("Fichiers que tu peux corriger", fichiers)
    agent = AgentEconome(nom=NOM, instructions=INSTRUCTIONS_CORRECTION, max_iterations=1, max_tokens_contexte=6000,
                         fin_valide=json_valide("corrections"))
    corrections = lire_json(agent.run(texte), ("corrections",))["corrections"]
    brouillons = [_brouillon_correction(campagne, zone, c, fichiers)
                  for c in (corrections if isinstance(corrections, list) else [])[:MAX_CORRECTIONS] if isinstance(c, dict)]
    brouillons = [b for b in brouillons if b]
    if not brouillons:
        raise ErreurAgent("Aucune correction utilisable.")
    return brouillons


def _brouillon_correction(campagne, zone, correction, fichiers):
    """Une correction contrôlée par le code, ou None si elle vise autre chose qu'une note du MJ."""
    fichier, nouveau = str(correction.get("fichier")), str(correction.get("nouveau") or "").strip()
    if fichier not in fichiers or not nouveau:
        traces.tracer(NOM, "INFO", f"Correction écartée par le code (fichier {fichier!r}).")
        return None
    ancien = correction.get("ancien") or None
    mode = "remplacer" if ancien and _lire(campagne, fichier).count(ancien) == 1 else "ajouter"
    avertissements = []
    if ancien and mode == "ajouter":
        avertissements.append(f"Le passage à remplacer (« {ancien} ») n'a pas été retrouvé mot pour mot : la correction "
                              "sera ajoutée à la fin du fichier et l'ancien passage restera. À corriger à la main.")
        traces.tracer(NOM, "INFO", avertissements[0])
    return {"nature": "correction", "titre": f"Correction : {zone['titre']}", "contenu": nouveau, "monstres": [],
            "justification": str(correction.get("justification") or ""), "fichier": fichier, "mode": mode,
            "ancien": ancien if mode == "remplacer" else None, "avertissements": avertissements}
