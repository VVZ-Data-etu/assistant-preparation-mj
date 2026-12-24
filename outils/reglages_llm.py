"""
Réglages du LLM propres au projet, appliqués sans modifier le kit (common/).

Erreur 429 : l'offre gratuite de Groq plafonne les tokens PAR MINUTE. Une analyse complète
envoie 7 000 à 15 000 tokens en moins d'une minute ; les attentes du kit (2+5+10+20 = 37 s)
ne suffisent pas à vider la fenêtre d'une minute. On attend donc plus longtemps (2 min au total).

Modèles gpt-oss : leur raisonnement compte dans la limite de sortie et peut couper le JSON final
(mesuré : 10 réponses sur 33 avec gpt-oss-120b). On leur demande un raisonnement court.
"""

from common import llm

# Dollars par million de tokens (entrée, sortie), lus le 24/12/2026 sur console.groq.com/docs/models
PRIX = {"qwen/qwen3.8-27b": (0.80, 4.00), "openai/gpt-oss-120b": (0.33, 0.71), "openai/gpt-oss-20b": (0.17, 0.36)}
ATTENTES_429_PROJET = [10, 20, 30, 60]
_appeler_du_kit = llm._appeler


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
    llm.ATTENTES_429[:] = ATTENTES_429_PROJET


def resume_couts():
    """Le tableau des coûts du kit, au prix du modèle utilisé. Sans prix connu, il ne donne que les tokens."""
    if llm.MODELE not in PRIX:
        print(f"Prix inconnu pour {llm.MODELE} : les coûts affichés valent 0 (à ajouter dans PRIX, outils/reglages_llm.py).")
    return llm.resume_couts(*PRIX.get(llm.MODELE, (0, 0)))
