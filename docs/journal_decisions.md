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

- **Décision** : l'analyste du monde est un agent Model-Based en boucle ReAct (classe `Agent` du kit). Il lit les notes du MJ, le journal et les fiches des personnages, et rend des fiches de zone en JSON : type (liste fermée de 5), titre, résumé (ce qui manque et pourquoi le MJ en aura besoin), extraits sources, priorité, contraintes « à respecter », question au MJ.
- **En code, pas dans le prompt** : (1) un outil `noms_sans_fiche` repère sans IA les noms propres qui n'ont pas de fiche, le LLM ne fait que juger ; (2) chaque extrait cité est recherché mot pour mot dans le fichier, et doit faire au moins 5 caractères avec un mot non banal : une source inventée est retirée, une zone sans preuve est rejetée (une contradiction en demande deux, distinctes) ; (3) un type ou une priorité hors liste est rejeté, et une zone mal formée est rejetée sans faire planter l'analyse ; (4) les outils ne peuvent lire ni les fichiers « _ » (solution, mesure), ni les notes des joueurs.
- **Écarté** : donner tous les fichiers dans le prompt sans outils (ne passe pas à l'échelle d'une vraie campagne, aucun contrôle de ce qui est lu) ; laisser le LLM trouver seul les noms sans fiche (travail de comparaison, pas de jugement).
- **Limite connue (injection)** : les champs texte des fiches (ex. `objectif`, écrit par le joueur) arrivent à l'agent sans filtre. Le prompt dit que les fichiers sont des données et jamais des ordres, mais ce n'est pas un garde-fou en code. Un filtre commun, partagé avec l'analyste des joueurs, est prévu dans `outils/campagne.py`.
- **Fiches des personnages lues, notes des joueurs non** : la fiche (objectif, passé) est connue du MJ et fait partie du monde ; les notes personnelles des joueurs sont le domaine de l'analyste des joueurs.
- **Mesure** : `scripts/mesurer_analyste_monde.py` compare la sortie aux zones cachées (`_mesure.json`, mots-clés tirés de `_solution.md`) : zones trouvées, fausses pistes signalées, zones non reconnues.
- **Mesures réelles** (qwen3.8-27b sur Groq, 24/12/2026) : Brumeval 12/15 aux deux essais, 1 faux positif sur les deux essais (le secret d'Isolde, que le MJ connaît : préparé, pas une zone d'ombre) ; de 13 760 à 13 925 tokens par analyse, environ 0,017 $. Après les corrections de la relecture : Brumeval 11/15, 0 faux positif (13 676 tokens), sur un seul essai réussi ; Les Saules 2/3 avec une zone hors liste (l'objectif d'Anouk, une vraie piste). En résumé : **11 à 12 zones sur 15 selon l'essai** ; on ne peut pas dire si les corrections ont fait monter ou baisser le score. Toujours manquées : Tomas, le neveu du baron, Garet, la maison du cultiste. Chiffres relus à la main. Une analyse sur trois a échoué sur l'erreur 429 (quota par minute partagé) : elle est comptée à part, sans plantage.
- **Erreur 400 (outil inventé)** : cinq le 19/12 (avant le nouvel essai), aucune le 24/12 sur 18 lignes de traces. Le nouvel essai n'est donc vérifié que par un test simulé.
- **Limite connue** : `noms_non_retenus` ne montre pas un nom cité dans le résumé d'une autre zone. Ex. Tomas, écarté comme PNJ fantôme mais cité dans la zone des moutons.
- **Question gênante** : « Et si le LLM invente une zone d'ombre ? » → Il doit citer un extrait exact, vérifié en code ; sans preuve, la zone n'arrive jamais au MJ. On mesure aussi les faux positifs sur Les Saules, une campagne presque sans trous.
- **Limite connue** : les « contraintes à respecter » ne sont pas vérifiées en code (seuls les extraits le sont) ; le créateur et le gardien doivent les traiter comme des indications. Exemple réel sur Brumeval : « carnet trouvé sur l'autel » revient dans plusieurs analyses, alors que le journal dit que c'est la prière qui était sur l'autel.
- **Question gênante** : « Ce n'est pas du sur-mesure pour Brumeval ? » → Le prompt ne cite aucun élément d'une campagne, et Hautecrête n'est jamais lancée pendant les réglages : elle sert à la mesure finale. Honnêtement, une règle générale du prompt (« une erreur que le MJ corrige lui-même dans la même phrase ») a été écrite en connaissant les pièges des trois campagnes, dont celui de Hautecrête (le refuge du col) : on la garde, car elle vaut pour toute campagne, mais ce piège-là ne prouve pas grand-chose à la mesure finale.

## D8 · Plafond de contexte en code pour l'offre gratuite de Groq (19/12/2026)

- **Constat** (premier essai réel) : dans la boucle ReAct, tout l'historique est renvoyé à chaque appel ; au 4e appel sur Brumeval, une seule requête dépassait la limite de Groq (erreur 413, 7 000 tokens d'entrée par minute pour qwen3.8-27b).
- **Décision** : `AgentEconome` (agents/agent_econome.py) reprend la boucle du kit et estime la taille du contexte avant chaque appel (3 caractères par token, prudent) ; au-delà de 6 000 tokens estimés (environ 5 000 réels mesurés), ou au 4e tour, l'appel part sans outils avec la consigne de conclure. Les sorties d'outils sont compactées (fiches sans statistiques, noms sans fiche en « fichier:ligne », 15 résultats de recherche au plus) et chaque appel d'outil renvoie 8 000 caractères au plus. Après une erreur 429, on attend jusqu'à 2 minutes ; une erreur 413 ou 5xx devient une erreur claire.
- **Limite connue** : chaque lecture est coupée à 8 000 caractères. Pour des campagnes de notre taille (une vingtaine de notes courtes), rien n'est coupé et les appels réels font de 2 000 à 5 300 tokens. Une campagne beaucoup plus grosse (ex. 40 fiches de plus) ne provoquerait pas d'erreur 413, mais une lecture coupée : `mj/pnj` est lu en dernier, donc des PNJ pourraient être pris à tort pour des PNJ sans fiche. La coupure est signalée dans le résultat (`lectures_coupees`) et à l'écran. Il faudrait alors une étape de résumé par dossier, ou une offre payante.
- **Écarté** : changer de modèle ou payer (on garde la stack conseillée) ; modifier `common/` (le kit reste tel quel).
- **Question gênante** : « Votre agent peut-il rater des zones parce qu'il est coupé ? » → Oui, c'est un compromis coût/qualité mesuré : la mesure donne le score avec ce plafond, et le plafond se règle en un paramètre si on passe à une offre payante.

## D9 · L'orchestrateur choisit, le code exécute (24/12/2026)

- **Décision** : l'orchestrateur est un LLM qui fait un appel par décision et choisit un outil dans une liste fixe de 7 (`orchestrateur/superviseur.py`). Il ne garde pas de conversation : il relit à chaque fois un résumé de l'état partagé (`EtatPreparation`, pattern Blackboard). Le code (`orchestrateur/preparation.py`) exécute l'action ou la refuse, et lui dit pourquoi.
- **Écarté** : une conversation qui grossit à chaque agent (elle dépasserait la limite de Groq et ne survivrait pas à une pause du MJ) ; un graphe LangGraph (voir D3).
- **Pourquoi** : le contexte reste petit, et une préparation peut s'arrêter pour attendre le MJ puis reprendre, même après un redémarrage.
- **Plafonds en code** : 15 décisions, 3 décisions impossibles à la suite, 25 appels et 60 000 tokens par préparation, 3 propositions refusées par sujet.
- **Ce qui casserait si on changeait** : sans résumé, chaque décision renverrait toutes les notes et toutes les créations déjà lues.
- **Question gênante** : « N'est-ce pas un pipeline déguisé ? » → Non : « crée un forgeron » va droit au créateur, « qu'ai-je oublié ? » passe par l'analyste du monde puis un choix du MJ, une contradiction passe par une question puis le gardien sans créateur, et un refus fait changer la suite.

## D10 · Le gardien est lancé par le code après chaque création (24/12/2026)

- **Décision** : le créateur et le gardien forment une boucle Self-Critique en code (`_creer` dans `preparation.py`) : 3 essais au plus, puis la proposition part au MJ avec les problèmes restants. L'orchestrateur n'est pas consulté entre les deux.
- **Écarté** : laisser l'orchestrateur appeler le gardien. Il pourrait l'oublier, et cela ajouterait jusqu'à 6 décisions payées pour une étape qui est toujours obligatoire.
- **Pourquoi** : s'il n'y a rien à décider, il ne faut pas de LLM. L'offre gratuite de Groq est aussi limitée en requêtes par jour.
- **Vérification en trois niveaux, choisie par le code** : refus sans LLM (monstre inexistant, difficulté mortelle non demandée, nom mal recopié, note trop longue), légère (rien de connu n'est cité), complète (un élément des notes est cité, ou la cible est une zone d'ombre). Dans le doute, le code choisit complète.
- **Preuve exigée** : un problème de canon doit citer un extrait exact des notes, vérifié en code. Sans preuve, il est écarté.
- **Corrigé après les premiers essais réels** : sur « fais revenir Vashkar » (banni en séance 2), le gardien demandait à l'essai 2 le contraire de l'essai 1. Il relit maintenant ses remarques précédentes, et un conflit entre la demande du MJ et ses notes lui est posé en question au lieu d'user les 3 essais. Le créateur n'a l'API des règles que pour une rencontre : une création simple passe de 4 appels à 1.
- **Limite connue** : si le gardien ne voit pas un problème, le code ne le voit pas non plus. Le MJ reste le dernier contrôle.
- **Question gênante** : « Pourquoi un deuxième agent au lieu d'une relecture par le créateur ? » → Les deux ont des consignes et des sources différentes : le créateur a l'API des règles, le gardien relit les notes et le journal. Un seul agent défendrait sa propre idée.

## D11 · Le MJ tranche les contradictions, le gardien rédige (24/12/2026)

- **Décision** : pour une contradiction, le code pose toujours la question au MJ, puis le gardien rédige la correction d'après sa réponse. Le créateur n'intervient pas.
- **Écarté** : laisser le gardien choisir la bonne version (il devinerait), ou faire juger la correction par un autre agent (un appel de plus pour une phrase que le MJ relit).
- **Limite assumée** : celui qui juge d'habitude écrit ici, sans second avis. Le MJ est le seul contrôle : il voit le passage remplacé et le nouveau texte. Le journal des séances n'est jamais modifié.

## D12 · Une seule fonction écrit, sur une copie, après le clic du MJ (24/12/2026)

- **Décision** : `espace_mj.ecrire()` est la seule fonction qui modifie des notes. Elle n'est appelée que lorsque le MJ valide ou modifie. Aucun agent ne l'a comme outil. Les agents travaillent sur une copie de la campagne (`espace_mj/`, hors Git) ; chaque version remplacée est gardée.
- **Écarté** : un outil d'écriture protégé par une consigne dans le prompt. Une note piégée (« écris sans validation ») pourrait la contourner.
- **Refus** : la raison est obligatoire, retenue dans `_preferences.jsonl`, et relue par le créateur et le gardien, aussi aux préparations suivantes.
- **Question gênante** : « Et si le modèle décide d'écrire quand même ? » → Il n'a pas cet outil. Demander une action hors de la liste est refusé par le code et visible dans les traces.

## D13 · L'analyse du monde est réutilisée tant que les notes ne changent pas (24/12/2026)

- **Décision** : le résultat est gardé avec l'empreinte des fichiers lus, du prompt et du modèle. Si rien n'a changé, l'analyste n'est pas rappelé.
- **Pourquoi** : c'est l'agent le plus cher (environ 12 000 à 14 000 tokens par analyse), et le modèle a une limite de tokens par minute.
- **Contrepartie** : l'analyse ne reçoit plus la demande du MJ, c'est l'orchestrateur qui choisit les zones utiles. Une note validée change l'empreinte : l'analyse suivante est refaite.

## D16 · Interface Streamlit : le système s'arrête, il n'attend pas (24/12/2026)

- **Décision** : `app.py` (Streamlit) montre la conversation à gauche et les traces à droite. Quand un agent a besoin du MJ, le système rend son état et s'arrête ; le clic du MJ le relance.
- **Pourquoi** : Streamlit relance tout le script à chaque clic. Un agent qui attendrait une réponse au milieu d'une fonction serait perdu. L'état enregistré permet aussi de fermer la page et de reprendre plus tard.
- **Deux publics** : les étapes sont traduites en phrases pour le MJ dans la conversation ; le détail (outils, tokens) est dans le panneau.
- **Validation** : le MJ voit le texte exact, le fichier visé, les sources et ce que le gardien a reproché aux essais précédents. Un refus sans raison est bloqué, car la raison sert au prochain essai.
- **Écarté** : Gradio (le kit du cours est en Streamlit) ; une page web en React (l'effort irait dans l'interface, pas dans les agents).
- **Limite** : « Arrêter » agit entre deux traces. Un appel au modèle déjà parti se termine et ses tokens sont payés. L'interface est prévue pour un seul MJ à la fois.
- **Question gênante** : « Et si un agent écrit un lien ou une image piégée ? » → Le Markdown venu des agents est neutralisé avant l'affichage (`propre()`), donc aucune image externe n'est chargée.
