"""
Réglages du LLM propres au projet, appliqués sans modifier le kit (common/).

Erreur 429 : l'offre gratuite de Groq plafonne les tokens PAR MINUTE. Une analyse complète
envoie 7 000 à 15 000 tokens en moins d'une minute ; les attentes du kit (2+5+10+20 = 37 s)
ne suffisent pas à vider la fenêtre d'une minute. On attend donc plus longtemps (2 min au total).

Modèles gpt-oss : leur raisonnement compte dans la limite de sortie et peut couper le JSON final
(mesuré : 10 réponses sur 33 avec gpt-oss-120b). On leur demande un raisonnement court.

Limite de SORTIE par minute (1 000 tokens pour qwen3.8-27b) : sans taille maximale demandée, Groq en estime
une, et refuse la requête si elle dépasse la limite (« Request too large... Limit 1000, Requested 1344 »).
Attendre n'y change rien : on renvoie la requête avec cette limite comme taille maximale. Une réponse finale
plus longue est alors coupée ; les analystes gardent les objets complets et le MJ en est averti.
"""

import re
from types import SimpleNamespace

import openai

from common import llm, traces

# Dollars par million de tokens (entrée, sortie), lus le 24/12/2026 sur console.groq.com/docs/models
PRIX = {"qwen/qwen3.8-27b": (0.80, 4.00), "openai/gpt-oss-120b": (0.33, 0.71), "openai/gpt-oss-20b": (0.17, 0.36)}
ATTENTES_429_PROJET = [10, 20, 30, 60]
_appeler_du_kit = llm._appeler
_client_du_kit = llm.client


def _creer(**parametres):
    creer = _client_du_kit().chat.completions.create
    try:
        return creer(**parametres)
    except openai.RateLimitError as erreur:
        limite = re.search(r"Request too large.*?output tokens per minute.*?Limit (\d+)", str(erreur), re.S)
        if not limite or "max_tokens" in parametres:
            raise
        traces.tracer("Groq", "INFO", f"Sortie estimée trop longue : requête renvoyée, {limite[1]} tokens de réponse au plus.")
        return creer(**parametres, max_tokens=int(limite[1]))


def _appeler(parametres, agent):
    if "gpt-oss" in parametres["model"]:
        parametres = {**parametres, "reasoning_effort": "low"}
    try:
        return _appeler_du_kit(parametres, agent)
    except llm.ErreurLLM as erreur:
        # le kit dit « attendez une minute », ce qui est faux quand c'est le quota du JOUR qui est atteint
        if "per day" in str(erreur.__context__):
            raise llm.ErreurLLM(f"Quota du jour atteint pour {parametres['model']}. Reprenez dans quelques heures, "
                                "la préparation est enregistrée.", code="429") from None
        raise


def appliquer():
    llm._appeler = _appeler
    llm.client = lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_creer)))
    llm.ATTENTES_429[:] = ATTENTES_429_PROJET


def resume_couts():
    """Le tableau des coûts du kit, au prix du modèle utilisé. Sans prix connu, il ne donne que les tokens."""
    if llm.MODELE not in PRIX:
        print(f"Prix inconnu pour {llm.MODELE} : les coûts affichés valent 0 (à ajouter dans PRIX, outils/reglages_llm.py).")
    return llm.resume_couts(*PRIX.get(llm.MODELE, (0, 0)))
