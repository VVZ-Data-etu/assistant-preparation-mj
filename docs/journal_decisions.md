# Journal des décisions

Une entrée par choix tranché. Ce journal deviendra la partie « décisions d'architecture »
du dossier (section 3) et sert de préparation à la défense.

Format : **Décision** · options écartées · pourquoi · ce qui casserait si on changeait · question gênante possible et notre réponse.

---

## D1 · Sujet : aider le MJ à préparer sa séance (17/12/2026)

- **Décision** : un assistant multi-agent qui repère les « zones d'ombre » de la campagne (ce que les joueurs risquent d'explorer et que le MJ n'a pas préparé) et propose du contenu cohérent, que le MJ valide.
- **Écarté** : un MJ IA qui joue à la place de l'humain (trop proche de l'exemple 4 du cours, peu de décisions), avis Steam vers tickets, modération Discord.
- **Pourquoi** : vrai besoin d'un MJ novice, plusieurs expertises distinctes (monde, joueurs, création, règles), l'humain garde la décision.
- **Question gênante** : « Un seul bon prompt ne suffirait-il pas ? » → Non : un agent unique jugerait sa propre création et mélangerait dans un seul contexte le monde du MJ, la tête des joueurs et les règles. Voir docs/fiche_projet_et_grille.md (Q3, Q4, Q8).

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

## D6 · Grille de pertinence : réponses nuancées à Q5, Q6 et Q7 (19/12/2026)

- **Décision** : Q5 « En partie », Q6 « Oui, moyen », Q7 « En partie », plutôt que des « Oui » partout.
- **Pourquoi** : le volume est faible (une préparation par séance), aucune somme d'argent n'est en jeu, et il n'y a pas d'audit. Des « Oui » faciles seraient attaquables.
- **Question gênante** : « Une erreur ne coûte rien, c'est un jeu ? » → Une erreur écrite dans les notes casse la cohérence devant les joueurs et coûte des heures de préparation ; c'est pourquoi rien n'est écrit sans validation du MJ.

## D7 · Analyste du monde : liste fermée, preuves vérifiées en code (19/12/2026)

- **Décision** : l'analyste du monde est un agent Model-Based en boucle ReAct (classe `Agent` du kit). Il lit les notes du MJ, le journal et les fiches des personnages, et rend des fiches de zone en JSON : type (liste fermée de 5), résumé, extraits sources, enjeu, priorité, contraintes « à respecter », question au MJ.
- **En code, pas dans le prompt** : (1) un outil `noms_sans_fiche` repère sans IA les noms propres qui n'ont pas de fiche, le LLM ne fait que juger ; (2) chaque extrait cité est recherché mot pour mot dans le fichier : une source inventée est retirée, une zone sans preuve est rejetée (une contradiction en demande deux) ; (3) un type hors liste est rejeté ; (4) les outils ne peuvent lire ni les fichiers « _ » (solution, mesure), ni les notes des joueurs.
- **Écarté** : donner tous les fichiers dans le prompt sans outils (ne passe pas à l'échelle d'une vraie campagne, aucun contrôle de ce qui est lu) ; laisser le LLM trouver seul les noms sans fiche (travail de comparaison, pas de jugement).
- **Fiches des personnages lues, notes des joueurs non** : la fiche (objectif, passé) est connue du MJ et fait partie du monde ; les notes personnelles des joueurs sont le domaine de l'analyste des joueurs.
- **Mesure** : `scripts/mesurer_analyste_monde.py` compare la sortie aux zones cachées (`_mesure.json`, mots-clés tirés de `_solution.md`) : zones trouvées, fausses pistes signalées, zones non reconnues.
- **Question gênante** : « Et si le LLM invente une zone d'ombre ? » → Il doit citer un extrait exact, vérifié en code ; sans preuve, la zone n'arrive jamais au MJ. On mesure aussi les faux positifs sur Les Saules, une campagne presque sans trous.
- **Question gênante** : « Ce n'est pas du sur-mesure pour Brumeval ? » → Le prompt ne cite aucun élément d'une campagne ; Hautecrête n'est jamais utilisée pour le régler et sert à la mesure finale.

## D8 · Plafond de contexte en code pour l'offre gratuite de Groq (19/12/2026)

- **Constat** (premier essai réel) : dans la boucle ReAct, tout l'historique est renvoyé à chaque appel ; au 4e appel sur Brumeval, une seule requête dépassait la limite de Groq (erreur 413, 7 000 tokens d'entrée par minute pour qwen3.8-27b).
- **Décision** : `AgentEconome` (agents/agent_econome.py) reprend la boucle du kit et estime la taille du contexte avant chaque appel ; au-delà de 5 000 tokens, ou au 4e tour, l'appel part sans outils avec la consigne de conclure. Les sorties d'outils sont compactées (fiches sans statistiques, noms sans fiche en « fichier:ligne », 15 résultats de recherche au plus). Après une erreur 429, on attend jusqu'à 2 minutes.
- **Écarté** : changer de modèle ou payer (on garde la stack conseillée) ; modifier `common/` (le kit reste tel quel).
- **Question gênante** : « Votre agent peut-il rater des zones parce qu'il est coupé ? » → Oui, c'est un compromis coût/qualité mesuré : la mesure donne le score avec ce plafond, et le plafond se règle en un paramètre si on passe à une offre payante.

## D9 · Analyste des joueurs : une discussion qui s'arrête et reprend (24/12/2026)

- **Décision** : l'analyste des joueurs est un agent Model-Based en boucle ReAct. Il lit les notes et les fiches des joueurs et le journal, pose 1 à 3 questions au MJ, puis prédit ce que les joueurs vont tenter. L'agent ne garde rien en mémoire entre deux tours : il rend ses questions et s'arrête, l'orchestrateur garde les échanges dans l'état partagé et le rappelle avec les réponses.
- **Écarté** : un outil « demander au MJ » qui attend la réponse au milieu de la boucle (Streamlit relance le script à chaque clic, l'attente serait perdue) ; prédire sans rien demander (l'agent ne peut pas savoir qu'un joueur sera absent).
- **En code, pas dans le prompt** : une prédiction doit citer un extrait retrouvé mot pour mot (note, fiche, journal ou réponse du MJ) et un joueur qui existe, sinon elle est rejetée ; si le MJ ne répond à rien, il n'est plus questionné ; à la reprise, le code remet lui-même les lectures dans la demande, ce qui économise un appel au LLM.
- **Il ne lit pas les notes du MJ** : il doit raisonner avec ce que les joueurs savent. Le code lui ajoute seulement l'information « le MJ a déjà une fiche sur cette cible : oui ou non ».
- **Ce qui casserait si on changeait** : fusionné avec l'analyste du monde, il connaîtrait les secrets du MJ et prédirait des actions que les joueurs n'ont aucune raison de tenter.
- **Question gênante** : « Comment prouvez-vous qu'une prédiction est juste ? » → On ne peut pas : seul le jeu le dira. On prouve qu'elle s'appuie sur un fait réel (citation vérifiée) et on compare aux projets écrits dans nos campagnes de test. Une prédiction hors liste est affichée « à relire », pas comptée fausse.

## D10 · Notes des joueurs : un contenu non fiable (24/12/2026)

- **Constat** : un joueur peut écrire dans ses notes une consigne pour l'IA, ou un faux « c'est convenu avec le MJ », et obtenir un objet dans la préparation.
- **Décision, quatre couches** : (1) le code retire les lignes qui ressemblent à un ordre donné à une IA et les montre au MJ ; (2) le reste est encadré par des balises et le prompt dit que c'est une donnée ; (3) l'agent n'a que des outils de lecture, seuls les champs prévus sortent, raccourcis, et les contraintes transmises au créateur sont écrites par le code ; (4) rien n'est écrit dans les notes sans la validation du MJ.
- **Écarté** : se fier au filtre seul (une attaque bien tournée ne contient aucun mot suspect, voir `donnees/injections/subtile.md`) ; ne pas lire les notes des joueurs (on perd la raison d'être de l'agent).
- **Question gênante** : « Votre filtre est contournable ? » → Oui, et c'est prévu : il n'arrête que les attaques évidentes. Un titre ou un résumé influencé par une note peut encore passer. La dernière barrière est le MJ, qui voit la source de chaque prédiction.
