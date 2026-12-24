# Grille de pertinence et fiche projet

## Grille de pertinence

| | Question | Oui / non | Justification tirée du cas |
| --- | --- | --- | --- |
| Q1 | Les étapes sont-elles connues d'avance, et toujours les mêmes ? | Non | Le MJ écrit librement ce qu'il veut préparer (« les joueurs vont sûrement aller dans la forêt »). Selon la demande et ce qu'on trouve, on passe ou non par l'analyste des joueurs, le créateur ou le gardien. Une contradiction va directement au gardien, sans créateur. |
| Q2 | Faut-il agir sur des systèmes ou lire des données externes ? | Oui | Lire et chercher dans les fichiers de campagne (notes du MJ, journal des séances, notes des joueurs), interroger l'API publique des règles dnd5eapi.co (monstres, statistiques, XP), écrire les ajouts validés dans les notes du MJ. |
| Q3 | Faut-il décider en cours de route selon ce qu'on observe ? | Oui | On ne sait pas d'avance quelles zones d'ombre existent ni ce que répondra le MJ. Le gardien choisit une vérification légère ou complète selon la création (une meute de loups contre le retour du démon Vashkar, banni en séance 2). Le créateur recommence de 1 à 3 fois selon le retour du gardien. |
| Q4 | La tâche demande-t-elle plusieurs expertises distinctes ? | Oui | Quatre métiers avec des sources différentes : lire le monde du MJ (notes et journal), lire la tête des joueurs (leurs notes et fiches, dialogue avec le MJ), inventer du contenu (API des règles), juger la cohérence et les règles (canon, règles maison contre règles officielles). Celui qui invente ne doit pas juger sa propre invention. |
| Q5 | Y a-t-il du volume ou des sous-tâches indépendantes ? | En partie | Les deux analyses (monde et joueurs) n'ont pas besoin l'une de l'autre et pourraient tourner en même temps. Le volume reste faible : une préparation par séance. |
| Q6 | Une erreur coûte-t-elle cher ? | Oui, moyen | Pas d'argent en jeu, mais une erreur écrite dans les notes du MJ casse la cohérence de la campagne devant les joueurs (un PNJ mort qui revient) et coûte des heures de préparation. D'où : rien n'est écrit sans le clic « Valider » du MJ, avec un historique des versions. |
| Q7 | Faut-il expliquer et tracer chaque décision ? | En partie | Pas d'audit ni de conformité. Mais le MJ doit savoir pourquoi on lui propose quelque chose : chaque zone d'ombre et chaque prédiction cite le fait qui la justifie. Les traces montrent aussi quel agent l'orchestrateur a choisi. |
| Q8 | Le résultat gagne-t-il à être relu et critiqué ? | Oui | Une création peut contredire le canon ou les règles sans que le créateur le voie. Le gardien relit et renvoie un retour précis (pattern Self-Critique : un second agent joue le critique), avec un plafond de 3 essais. |

**Niveau retenu : système multi-agent orchestré.** Un agent unique aurait dans un même contexte les notes du MJ, celles des joueurs, les règles et sa propre création à juger. Il jugerait ce qu'il vient d'inventer, et on ne pourrait pas lancer seulement l'analyse du monde pour économiser des tokens.

### Parties du système qui n'ont pas besoin d'agent

| Partie | Fait en | Pourquoi |
| --- | --- | --- |
| Repérer les noms cités sans fiche (PNJ, lieux) | Code | Comparer une liste de noms à une liste de fichiers ne demande aucun jugement. |
| Savoir si une création cite un élément déjà connu | Code | Recherche de noms dans les notes ; c'est ce qui déclenche la vérification complète. |
| Calculer statistiques et difficulté d'une rencontre | Code | Une formule fixe donne toujours le bon résultat ; un LLM peut se tromper en calcul. |
| Compter les essais, plafonner le budget de tokens | Code | Un garde-fou doit tenir même si le LLM dérive. |
| Autoriser seulement les agents d'une liste fixe | Code | L'orchestrateur ne peut pas appeler un agent qui n'existe pas. |
| Écrire les ajouts validés et garder l'historique | Code | Action mécanique, déclenchée uniquement par le clic du MJ. |

## Fiche projet

| | |
| --- | --- |
| **Nom du projet** | Assistant de préparation de séance pour MJ |
| **Membres du groupe** | Victor Van Zieleghem, Adrien Dai Pra |
| **Problème métier** | Un maître du jeu (MJ) prépare seul chaque séance de jeu de rôle, en relisant ses notes et le journal des séances passées, pendant plusieurs heures. Il oublie des PNJ cités mais jamais décrits, se contredit d'une séance à l'autre, et se fait surprendre par des joueurs qui suivent une piste non prévue. Le coût : du temps de préparation, des improvisations incohérentes devant les joueurs, et un MJ novice qui abandonne. |
| **Utilisateurs et acteurs** | Utilisateur : le MJ, qui demande, répond aux questions et valide. Concernés : les joueurs (leurs notes sont lues, ils vivent le résultat en séance). Fournisseur de données : l'API publique des règles D&D 5e (dnd5eapi.co). |
| **Entrée** | Une demande libre du MJ (« les joueurs vont sûrement aller dans la forêt, prépare-moi quelque chose »), et les fichiers de la campagne : notes du MJ, journal des séances, notes et fiches des joueurs. |
| **Sortie** | Des propositions vérifiées (PNJ, lieu, rencontre, correction d'une contradiction), chacune avec sa justification. Celles que le MJ valide sont écrites dans ses notes, avec une nouvelle version. |
| **Pourquoi des agents ?** | (1) Le chemin change à chaque préparation : selon la demande, les zones trouvées et les réponses du MJ, on passe ou non par le créateur, et le gardien choisit une vérification légère ou complète. (2) Quatre expertises aux sources différentes, et celui qui invente ne doit pas juger sa création. Sans agent : repérer les noms sans fiche, calculer la difficulté, compter les essais, écrire les fichiers et l'historique. |

**Agents pressentis**

| Agent | Rôle en une phrase | Outils |
| --- | --- | --- |
| Orchestrateur (superviseur) | Lit la demande libre du MJ et les résultats déjà obtenus, et choisit l'agent suivant ou rend la main au MJ. | Les 4 agents, appelés comme outils (liste fixe) |
| Analyste du monde | Trouve dans les notes du MJ et le journal les zones d'ombre d'une liste fermée de 5 types, et rédige pour chacune une fiche avec les contraintes « à respecter ». | Recherche dans les notes et le journal, lecture des fiches de personnage |
| Analyste des joueurs | Discute avec le MJ au début, lit les notes des joueurs et prédit ce qu'ils vont tenter, chaque prédiction citant le fait qui la justifie. | Lecture des notes et fiches des joueurs, question au MJ |
| Créateur | Comble une zone d'ombre ou prépare une piste prédite (PNJ, lieu, rencontre) en respectant la fiche de zone. | API des règles (monstres, objets), fiche de zone |
| Gardien du canon et des règles | Vérifie chaque création (règles et niveau, plus le canon si un élément connu est cité), arbitre entre règles officielles et règles maison, et renvoie un retour précis. | API des règles, calcul de difficulté (code), recherche dans les notes, préférences du MJ |

| | |
| --- | --- |
| **Outils réels envisagés** | API publique [dnd5eapi.co](https://www.dnd5eapi.co) : gratuite, sans compte ni clé, testée le 18/12/2026 (statistiques du loup, 32 monstres de FP 1/4). Lecture, recherche et écriture dans les fichiers de campagne. |
| **Point de validation humaine** | Avant toute écriture dans les notes du MJ : il valide ou refuse chaque proposition. Un refus relance le créateur avec la raison, et la raison est retenue pour les prochaines fois. C'est là qu'une erreur coûterait cher (incohérence devant les joueurs). Aussi : après 3 essais refusés par le gardien, la proposition part au MJ avec les problèmes restants. |
| **Données utilisées** | Campagnes fictives générées par IA (notes du MJ, journal, notes et fiches des joueurs), avec leur origine indiquée. Règles officielles publiques (SRD 5.1 via l'API). Aucune donnée personnelle réelle. Hypothèse : le MJ a accès aux notes de ses joueurs (dossier partagé). |
| **Risque principal** | Système : l'orchestrateur LLM choisit le mauvais agent ou tourne en rond, ce qui coûte des tokens. Parades : liste fixe d'agents, plafond d'essais et de tokens, décisions visibles dans les traces. Projet : le périmètre est large ; on construit d'abord 3 agents (analyste du monde, créateur, gardien), puis l'analyste des joueurs. |
