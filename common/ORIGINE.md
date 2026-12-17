# Origine de ce dossier

Les fichiers de `common/` sont repris **sans modification** du kit de code du cours
« Architecture agentique & orchestrateurs d'agents IA » (Hénallux, 3e bachelier),
dossier `code/common/`. Ils sont cités ici conformément à l'énoncé du projet (§9).

| Fichier | Rôle |
|---|---|
| `llm.py` | appel au modèle, suivi des tokens, budget par demande, `traces.jsonl` |
| `agent.py` | classe `Agent` (boucle ReAct, outils, contrôle avant outil) |
| `traces.py` | affichage des traces et écouteur pour l'interface |
| `en_ligne.py` | mise en ligne Streamlit : secrets, mot de passe, export des traces |

Toute modification future de ces fichiers sera faite dans un commit séparé, expliquée dans le message.
