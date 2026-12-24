"""
AgentEconome : la classe Agent du kit, avec un plafond de taille de contexte (garde-fou en code).

Pourquoi : dans la boucle ReAct, tout l'historique (prompt, résultats des outils déjà lus) est
renvoyé au modèle à chaque appel. L'offre gratuite de Groq refuse une requête trop grosse
(erreur 413, ex. « Limit 7000 » tokens par minute pour qwen3.8-27b). Avant chaque appel, on
estime la taille de ce qui part ; si elle dépasse le plafond, ou au dernier tour, l'appel part
SANS outils avec la consigne de rendre la réponse finale : l'agent conclut au lieu de planter.

La boucle est celle de common/agent.py (Agent.run), seule la condition « dernier appel » est ajoutée.
"""

import json

import openai

from common import traces
from common.agent import Agent
from common.llm import ErreurLLM, chat, message_assistant, message_outil

CONSIGNE_FIN = ("Tu as assez lu : n'appelle plus d'outil. Rends maintenant ta réponse finale, "
                "exactement au format demandé.")


ESSAIS_APPEL_OUTIL_REFUSE = 3


def chat_avec_reessai(messages, tools, agent):
    """Groq refuse parfois lui-même un appel d'outil mal formé (erreur 400 « tool call validation
    failed », ex. un nom d'outil inventé comme « lire_docker »). Le modèle n'a rien vu : on refait
    simplement l'appel, jusqu'à 3 fois, au lieu d'arrêter toute l'analyse."""
    for essai in range(ESSAIS_APPEL_OUTIL_REFUSE):
        try:
            try:
                return chat(messages, tools=tools, agent=agent)
            except openai.APIStatusError as erreur:  # 413, 5xx... que le kit ne traduit pas
                raise ErreurLLM(f"Erreur {erreur.status_code} du fournisseur : {erreur.message}",
                                code=str(erreur.status_code)) from None
        except ErreurLLM as erreur:
            refus_outil = erreur.code == "400" and any(
                m in str(erreur) for m in ("tool call validation failed", "model called a tool"))
            if not refus_outil or essai == ESSAIS_APPEL_OUTIL_REFUSE - 1:
                raise
            traces.tracer(agent, "INFO", "Appel d'outil invalide refusé par Groq (erreur 400) : nouvel essai.")
            # refaire la même requête redonne souvent la même erreur : on rappelle les outils permis
            noms = ", ".join(o["function"]["name"] for o in tools or []) or "aucun, réponds directement"
            messages = [*messages, {"role": "user", "content": f"Outils permis maintenant : {noms}."}]


def estimer_tokens(messages):
    """Estimation prudente : environ 3 caractères par token en français (JSON compris)."""
    return len(json.dumps(messages, ensure_ascii=False)) // 3


class AgentEconome(Agent):
    def __init__(self, *args, max_tokens_contexte=5000, fin_valide=None, **kwargs):
        """fin_valide : (facultatif) fonction(texte) -> bool qui dit si une réponse finale a la
        bonne forme. Si elle répond False, on redemande UNE fois la réponse finale."""
        super().__init__(*args, **kwargs)
        self.max_tokens_contexte = max_tokens_contexte
        self.fin_valide = fin_valide

    def run(self, demande):
        messages = [
            {"role": "system", "content": self.instructions},
            {"role": "user", "content": demande},
        ]
        traces.tracer(self.nom, "DEMANDE", demande)

        for tour in range(self.max_iterations):
            taille = estimer_tokens(messages) + estimer_tokens(self.schemas)
            dernier = tour == self.max_iterations - 1 or taille > self.max_tokens_contexte
            if dernier:
                traces.tracer(self.nom, "INFO", f"Contexte d'environ {taille} tokens ou dernier tour : "
                                                "réponse finale demandée, sans outils.")
                messages.append({"role": "user", "content": CONSIGNE_FIN})
            message = chat_avec_reessai(messages, None if dernier else (self.schemas or None), self.nom)

            if dernier or not message.tool_calls:
                texte = message.content or ""
                if self.fin_valide and not self.fin_valide(texte):
                    # ex. le modèle écrit un appel d'outil en texte au lieu de conclure
                    traces.tracer(self.nom, "INFO", "Réponse finale mal formée : une seule nouvelle demande.")
                    messages += [{"role": "assistant", "content": texte},
                                 {"role": "user", "content": "Les outils ne sont plus disponibles. " + CONSIGNE_FIN}]
                    texte = chat_avec_reessai(messages, None, self.nom).content or ""
                traces.reponse(self.nom, texte)
                return texte

            if message.content:
                traces.pensee(self.nom, message.content)
            messages.append(message_assistant(message))
            for appel in message.tool_calls:
                messages.append(message_outil(appel, self.executer_outil(appel)))

        return ""  # jamais atteint : le dernier tour rend toujours la main
