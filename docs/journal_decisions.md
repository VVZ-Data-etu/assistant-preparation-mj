# Journal des décisions

Une entrée par choix tranché. Ce journal deviendra la partie « décisions d'architecture »
du dossier (section 3) et sert de préparation à la défense.

Format : **Décision** · options écartées · pourquoi · ce qui casserait si on changeait · question gênante possible et notre réponse.

---

## D1 · Sujet : aider le MJ à préparer sa séance (17/12/2026)

- **Décision** : un assistant multi-agent qui repère les « zones d'ombre » de la campagne (ce que les joueurs risquent d'explorer et que le MJ n'a pas préparé) et propose du contenu cohérent, que le MJ valide.
- **Écarté** : un MJ IA qui joue à la place de l'humain (trop proche de l'exemple 4 du cours, peu de décisions), avis Steam vers tickets, modération Discord.
- **Pourquoi** : vrai besoin d'un MJ novice, plusieurs expertises distinctes (monde, joueurs, création, règles), l'humain garde la décision.
- **Question gênante** : « Un seul bon prompt ne suffirait-il pas ? » → À compléter avec la grille de pertinence (phase 1).

## D2 · Orchestrateur : un LLM superviseur (17/12/2026)

- **Décision** : l'orchestrateur est un LLM (pattern Superviseur) qui lit la demande libre du MJ et choisit les agents ; ses règles sont dans son prompt.
- **Écarté** : un orchestrateur en code (if/else), 0 token et toujours la même décision, mais le MJ devrait cocher des cases.
- **Pourquoi** : le MJ écrit en langage libre, il faut comprendre une phrase ; le chemin change d'une préparation à l'autre (pas un pipeline).
- **Ce qui reste en code (garde-fous)** : rien n'est écrit sans le clic « Valider » du MJ ; 3 essais max entre créateur et gardien ; budget de tokens et d'appels par préparation ; liste fixe d'agents appelables.
- **Question gênante** : « Ça coûte plus cher, pourquoi ? » → On le mesure par agent dans les traces et on compare dans l'étude des coûts (piste : petit modèle pour l'orchestrateur).

## D3 · Technique : Python pur avec le kit du cours, Groq par défaut (17/12/2026)

- **Décision** : pas de framework d'agents ; on reprend `common/` du cours (cité dans `common/ORIGINE.md`). Groq par défaut, Ollama en plan B.
- **Écarté** : LangChain, CrewAI, OpenAI Agents SDK.
- **Pourquoi** : on voit et on peut expliquer toute la mécanique (boucle, outils, traces) ; c'est la stack conseillée du cours.
- **Question gênante** : « Pourquoi ne pas utiliser un framework ? » → Pour pouvoir expliquer chaque ligne en défense ; un framework cache la boucle et les coûts.

## D4 · Données : campagnes fictives générées par IA (17/12/2026)

- **Décision** : toutes les campagnes de test sont fictives et générées par IA, avec leur origine indiquée.
- **Pourquoi** : aucune donnée personnelle réelle n'est envoyée à Groq (serveurs aux États-Unis, RGPD) ; on peut cacher volontairement des zones d'ombre pour tester.

## D5 · Type du gardien : Model-Based avec mémoire des préférences (17/12/2026)

- **Décision** : le gardien du canon et des règles est décrit comme « Model-Based avec mémoire des préférences du MJ », pas « Learning ».
- **Pourquoi** : il ne modifie pas son modèle, il retient les refus du MJ et les relit ; parler de Learning serait exagéré et attaquable en défense.
