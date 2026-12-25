# 4. Modélisation CMMN

Le système est décrit par un seul case, « Préparer la prochaine séance de jeu de rôle », en deux diagrammes. Le premier montre tout le dossier. Le second ouvre le stage « Préparer une proposition ». Les sentries sont numérotées sans doublon d'un diagramme à l'autre (S1 à S14, puis S15 à S30).

## 4.1 Diagrammes

**Diagramme 1 : vue d'ensemble**

![Vue d'ensemble](1_vue_ensemble.png)

**Diagramme 2 : préparer une proposition**

![Préparer une proposition](2_preparer_proposition.png)

### Comment lire les pointillés

Une forme en pointillés est lancée ou non par l'Orchestrateur, qui est un LLM. Une forme en trait plein est lancée par le code dès que sa sentry est satisfaite : le LLM ne peut pas l'éviter. On voit ainsi que la vérification par le Gardien, la validation du MJ et l'écriture ne dépendent d'aucun choix du LLM.

### Pourquoi CMMN plutôt que BPMN

BPMN décrit un chemin connu d'avance. Ici, deux demandes du même MJ suivent deux chemins différents :

| Demande du MJ | Ce qui est activé | Ce qui ne l'est pas |
|---|---|---|
| « Crée-moi un marchand pour le village. » | S9, S15, S16, S18, S20, S25, S26, S13, X1 | Les deux analystes, le choix des sujets |
| « Qu'est-ce que j'ai oublié dans ma campagne ? » | S1, S5, S6, S11, une proposition par zone choisie (S13, S14), X1 | L'Analyste des joueurs |

BPMN pourrait représenter ces cas (passerelles inclusives, sous-processus ad hoc), mais le schéma serait moins lisible sur trois points :

- **Des tâches facultatives.** Les deux analystes, le choix des sujets et la question libre au MJ n'ont lieu que si le dossier en a besoin. CMMN a un symbole pour cela ; en BPMN, il faudrait ajouter des passerelles et leurs conditions autour de chaque tâche.
- **Plusieurs entrées dans le même stage.** « Préparer une proposition » a cinq entrées possibles (S9, S10, S11, S12, S14), et une seule suffit.
- **Un dossier qui évolue avec les décisions du MJ.** Un refus ne ramène pas à une étape fixe : la raison est retenue, puis l'Orchestrateur choisit un nouvel essai, une autre cible ou la fin.

Une partie du système reste un enchaînement fixe : création, contrôle en code, vérification, validation. BPMN suffirait pour ce morceau pris seul. Il est dans le case parce que son entrée et sa suite dépendent du dossier.

## 4.2 Légende

| Élément CMMN | Signification dans notre modèle |
|---|---|
| **Case plan model** | Une préparation de séance, de la demande du MJ au bilan |
| **Stage** | Une phase : comprendre la campagne, préparer une proposition (répétable, une fois par cible) |
| **Marqueur +** | Stage replié : son contenu est dans le diagramme 2 |
| **Task «agent»** | Un agent : un LLM avec ses instructions et ses outils |
| **Task simple** | Du code sans LLM : contrôler, écrire, retenir une raison |
| **Human task** | Le MJ doit répondre ; la préparation s'arrête jusqu'à sa réponse (bloquante) |
| **Tâche ou stage discrétionnaire** (pointillés, planning table) | L'Orchestrateur décide de le lancer ou non |
| **Milestone** | Un état atteint : zones repérées, proposition acceptée, proposition traitée |
| **Event listener** | Demande du MJ (action d'un utilisateur) ; essais terminés sans accord, budget dépassé ou LLM en panne (levés par le code) ; fin décidée par l'Orchestrateur |
| **Sentry d'entrée** (losange blanc) | Une règle « SI … ALORS » qui permet de démarrer |
| **Sentry de sortie** (losange noir) | Une règle qui ferme le case |
| **Case file item** | L'état partagé, lu par l'Orchestrateur et rempli avec les résultats des agents |
| **\#** | Répétable : relance après des questions, après un refus du Gardien, ou pour une autre cible |

L'Orchestrateur n'a pas de forme : c'est le Case Worker. Ses décisions et les contrôles du code sont les règles des sentries.

## 4.3 Correspondance entre le diagramme et le système

Sauf mention, les fonctions sont dans `orchestrateur/preparation.py`. Tous les éléments du diagramme existent dans le prototype.

| Élément du diagramme | Type CMMN | Agent, événement ou règle | Où dans le code |
|---|---|---|---|
| Case Worker | Note | Orchestrateur : choisit la prochaine action dans une liste fixe | `superviseur.decider`, `_etape`, `ACTIONS` |
| Demande du MJ envoyée | Event listener (utilisateur) | Texte libre du MJ | `demarrer` |
| Analyste du monde | Task «agent» discrétionnaire | Agent ; résultat réutilisé si les notes n'ont pas changé | `_analyser_monde`, `agents/analyste_monde.py` |
| Analyste des joueurs | Task «agent» discrétionnaire, # | Agent ; deux tours de questions au plus | `_analyser_joueurs`, `agents/analyste_joueurs.py` |
| Répondre aux questions ; Répondre à l'Orchestrateur | Human tasks | Pause de type « question » | `_questionner_mj`, `_repondre_question` |
| Choisir les sujets à préparer | Human task discrétionnaire | Pause de type « choix » | `_faire_choisir_mj`, `_repondre_choix` |
| Préparer une proposition | Stage discrétionnaire, # | Actions `creer` et `corriger_contradiction` | `_creer`, `_corriger` |
| Créateur | Task «agent», # | Agent | `agents/createur.py`, `creer` |
| Contrôler en code | Task, # | Règles sans LLM : longueur, monstre inconnu, difficulté mortelle non demandée, nom mal recopié, personnage dont le MJ demande le retour absent de la fiche | `agents/gardien.py`, `controle_code` et `verifier` |
| Gardien : vérifie | Task «agent», # | Agent (Self-Critique) | `agents/gardien.py`, `verifier` |
| Dire quelle version est la bonne | Human task | Pause de type « question » | `_corriger`, `_repondre_question` |
| Trancher entre ma demande et mes notes | Human task | Pause de type « question », lancée par le code : mort ou banni cité dans la demande, ou problème que le Gardien attribue à la demande | `_creer`, `_boucle_self_critique`, `_repondre_question` |
| Gardien : rédige la correction | Task «agent» | Agent ; une correction par fichier, 3 au plus | `agents/gardien.py`, `corriger` |
| Essais terminés sans accord | Event listener | 3e version refusée, ou budget dépassé pendant les essais | `_boucle_self_critique`, `MAX_ESSAIS`, `_creer` |
| Valider, modifier ou refuser | Human task, # | Pause de type « validation » | `_proposer`, `_repondre_validation` |
| Écrire dans les notes ; Retenir la raison | Tasks | Seuls points d'écriture | `outils/espace_mj.py`, `ecrire` et `retenir_refus` |
| Zones repérées ; Proposition acceptée ; Proposition traitée | Milestones | `monde_analyse` et zones non vides ; `statut` de la proposition ou de la zone | `orchestrateur/etat.py` |
| Budget dépassé ou LLM en panne | Event listener | Plafonds de tokens, d'appels et de décisions ; 3 décisions impossibles à la suite ; erreur du LLM | `avancer`, `_arreter` |
| Fin décidée par l'Orchestrateur | Event listener | Action `terminer` | `_terminer` |
| État partagé ; Cible choisie | Case file items | Classe `EtatPreparation`, enregistrée en JSON | `orchestrateur/etat.py` |

## 4.4 Tableau des sentries

« O. » signifie que l'Orchestrateur (LLM) juge la condition. Les autres conditions sont testées par le code.

| Sentry | Événement déclencheur | Condition | Tâche activée ou terminée |
|---|---|---|---|
| S1 | Demande envoyée | O. a besoin des zones d'ombre | Analyste du monde |
| S2 | Demande envoyée | O. veut prévoir les actions des joueurs | Analyste des joueurs |
| S3 | Analyste des joueurs terminé | A des questions, moins de 2 tours | Répondre aux questions |
| S4 | Réponses données | Aucune | Analyste des joueurs (#) |
| S5 | Analyste du monde terminé | Au moins une zone avec preuve vérifiée | Milestone Zones d'ombre repérées |
| S6 | Zones d'ombre repérées | O. préfère laisser choisir | Choisir les sujets |
| S7 | Analyste des joueurs terminé | O. préfère laisser choisir | Choisir les sujets |
| S8 | État partagé mis à jour | O. a besoin d'une information du MJ | Répondre à l'Orchestrateur |
| S9 | Demande envoyée | O. : la demande dit déjà quoi créer ou quelle erreur corriger | Préparer une proposition |
| S10 | Zones d'ombre repérées | O. retient une zone | Préparer une proposition |
| S11 | Choix du MJ terminé | Au moins un sujet choisi | Préparer une proposition |
| S12 | Analyste des joueurs terminé | O. retient une prédiction | Préparer une proposition |
| S13 | Proposition terminée | Écrite, refusée ou abandonnée | Milestone Proposition traitée |
| S14 | Proposition traitée | O. choisit un nouvel essai ou un autre sujet, pas déjà validé ; 3 refus au plus par sujet | Préparer une proposition (#) |
| S15 | Cible choisie | N'est pas une contradiction, pas de question à poser d'abord (S28) | Créateur |
| S16 | Création terminée | Aucune | Contrôler en code |
| S17 | Contrôle terminé | Refusé, moins de 3 essais | Créateur (#) |
| S18 | Contrôle terminé | Réussi | Gardien : vérifie |
| S19 | Vérification terminée | Refusée, moins de 3 essais, pas de question à poser (S29) | Créateur (#) |
| S20 | Vérification terminée | Acceptée | Valider, modifier ou refuser |
| S21 | Essais terminés sans accord | Aucune ; problèmes restants ou « non vérifiée » affichés | Valider, modifier ou refuser |
| S22 | Cible choisie | Est une contradiction | Dire quelle version est la bonne |
| S23 | Réponse du MJ donnée | Réponse non vide | Gardien : rédige la correction |
| S24 | Correction rédigée | Aucune ; une décision par fichier, 3 au plus, un refus arrête la suite | Valider, modifier ou refuser (#) |
| S25 | Décision du MJ | Valider ou modifier | Milestone Proposition acceptée |
| S26 | Proposition acceptée | Aucune | Écrire dans les notes |
| S27 | Décision du MJ | Refuser | Retenir la raison du refus |
| S28 | Cible choisie | La demande cite un élément mort, banni ou détruit ; le Gardien n'a encore rien demandé | Trancher entre ma demande et mes notes |
| S29 | Vérification terminée | Refusée à cause de la demande du MJ, moins de 3 essais, question pas encore posée | Trancher entre ma demande et mes notes |
| S30 | Réponse du MJ donnée | Aucune | Créateur (#) |
| X1 | Fin décidée par l'Orchestrateur | Aucune | Ferme le case avec un bilan |
| X2 | Budget dépassé ou LLM en panne | Plafond atteint sans version à montrer au MJ, 3 décisions impossibles à la suite, ou panne | Arrête le case sans rien écrire ; reprise possible si aucun plafond n'est atteint |
