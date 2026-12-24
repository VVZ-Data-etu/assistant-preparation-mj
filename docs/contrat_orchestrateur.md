# Contrat entre l'orchestrateur, les agents et l'interface

Ce fichier fixe ce que les morceaux du prototype s'échangent. Le code correspondant est dans
`orchestrateur/`. Tout changement de ce contrat se fait ici d'abord.

## 1. Les quatre fonctions utilisées par l'interface (`orchestrateur/preparation.py`)

```python
from orchestrateur import preparation

etat = preparation.demarrer("brumeval", "les joueurs vont sûrement aller dans la forêt")  # aucun appel LLM
etat = preparation.avancer(etat)               # travaille jusqu'à une pause ou la fin
etat = preparation.repondre(etat, reponse)     # enregistre la réponse du MJ, aucun appel LLM
etat = preparation.avancer(etat)               # la suite dépend de la réponse
```

Autres aides : `preparation.charger(campagne, id)` relit une préparation enregistrée,
`preparation.lister(campagne)` donne les préparations existantes (la plus récente d'abord),
`espace_mj.campagnes()` liste les campagnes et `espace_mj.reinitialiser(campagne)` remet les notes
d'une campagne dans leur état de départ (pour rejouer une démo). `espace_mj.fichiers(campagne)` liste les
notes du MJ et `espace_mj.lire(campagne, fichier)` donne leur texte. `preparation.bilan(etat)` renvoie
`{"resume", "ecrits": [{"titre", "fichier"}], "refusees": [{"titre", "raison"}], "non_traitees": [titres]}`.

`avancer` ne lève pas d'erreur pour un problème du LLM : l'état passe à `arrete` et `etat.message`
dit pourquoi ; rappeler `avancer` reprend l'action interrompue. `repondre` lève `ReponseInvalide` si la réponse ne correspond pas à l'attente.

## 2. L'état partagé (`EtatPreparation`, enregistré en JSON après chaque étape)

| Champ | Contenu |
|---|---|
| `id`, `campagne`, `demande` | identité de la préparation ; `id` est aussi l'identifiant `demande` de `traces.jsonl` |
| `statut` | `en_cours`, `attente_mj`, `termine`, `arrete` |
| `message` | bilan (si `termine`) ou raison de l'arrêt (si `arrete`) |
| `attente` | ce que le MJ doit faire (voir 3), `None` sinon |
| `zones` | zones d'ombre de l'analyste du monde, avec `id` (`Z1`...) et `statut` (`ouverte`, `traitee`, `abandonnee`) |
| `predictions` | prédictions de l'analyste des joueurs, avec `id` (`J1`...) et le même `statut` |
| `alertes` | passages de notes de joueurs qui ressemblent à une injection : `{"origine", "fichier", "texte"}`, à montrer au MJ |
| `echanges` | questions posées au MJ et réponses : `{"agent", "question", "reponse"}` |
| `choix_mj` | identifiants que le MJ a choisi de traiter, `None` s'il n'a pas eu à choisir |
| `propositions` | créations et corrections (voir 4), avec `id` (`P1`...) |
| `decisions` | décisions de l'orchestrateur : `{"numero", "outil", "arguments", "raison", "resultat", "refusee"}` (`refusee` : le code a bloqué l'action, ou l'agent a échoué) |
| `a_reprendre` | action choisie mais pas finie (pause ou coupure) : refaite sans nouvelle décision |
| `avertissements` | textes à montrer au MJ, ex. notes trop longues pour être toutes lues |
| `creation` | boucle créateur / gardien en cours : les essais déjà payés survivent à une erreur |
| `consommation` | `{"appels", "tokens"}` de cette préparation |

## 3. Les pauses : `etat.attente` et la réponse attendue

| `attente["type"]` | Autres champs | Réponse à passer à `repondre` |
|---|---|---|
| `question` | `agent`, `questions` : liste de `{"texte", "options"}` (`options` peut être vide : réponse libre) | `{"reponses": ["...", "..."]}`, une par question, texte vide accepté |
| `choix` | `question`, `options` (`{"id", "titre", "resume", "priorite"}`) | `{"choix": ["Z1", "Z4"]}`, liste vide = ne rien traiter |
| `validation` | `proposition_id` | `{"decision": "valider"}`, ou `{"decision": "modifier", "contenu": "..."}`, ou `{"decision": "refuser", "raison": "..."}` |

- **valider** : écrit dans les notes du MJ, l'ancienne version va dans l'historique.
- **modifier** : écrit le texte du MJ à la place de celui du créateur.
- **refuser** : rien n'est écrit, la raison (obligatoire) est retenue dans les préférences du MJ, et
  l'orchestrateur décide de la suite (nouvel essai avec la raison, ou autre sujet).

L'écriture n'existe que dans `repondre`. Aucun agent n'a d'outil d'écriture.

## 4. Une proposition

| Champ | Contenu |
|---|---|
| `id`, `cible` | `P1`, et la zone ou la prédiction comblée (`Z3`, `J1`), ou `None` pour une demande directe |
| `nature` | `pnj`, `lieu`, `rencontre`, `intrigue`, `correction` |
| `titre`, `contenu`, `justification` | `contenu` est le Markdown qui sera écrit |
| `fichier`, `mode` | où écrire, choisi par le code : `creer`, `ajouter`, ou `remplacer` (avec `ancien`, le passage remplacé) |
| `monstres`, `difficulte` | `[{"index", "nombre"}]` et le calcul fait en code (`None` sans monstre) : `{"difficulte": "négligeable, facile, moyenne, difficile ou mortelle", "xp", "xp_ajuste", "seuils", "niveaux_pj"}` |
| `avertissements` | textes à montrer au MJ : API des règles en panne, version non vérifiée par le gardien, passage à remplacer introuvable |
| `essais` | un élément par version : `{"numero", "contenu", "verification", "verdict", "problemes"}` |
| `problemes_restants` | non vide si le gardien refuse encore après 3 essais : **à montrer au MJ** |
| `statut` | `attente_mj`, `validee`, `modifiee`, `refusee` |
| `decision_mj`, `raison_mj` | remplis par `repondre` |

`verification` vaut `code` (monstre inconnu, difficulté mortelle non demandée, nom mal recopié, note trop
longue : refus sans LLM, qui compte comme un essai), `legere` ou `complete`.
Si la même erreur est écrite dans plusieurs notes, chaque fichier donne une proposition, validée l'une après l'autre.
Une correction n'a pas d'essais : le gardien la rédige d'après la réponse du MJ, et personne ne la rejuge
avant lui. Le MJ est le seul contrôle, il voit le passage remplacé (`ancien`) et le nouveau texte.
Un problème : `{"type": "canon | regles | preference", "explication", "correction", "source": {"fichier", "extrait"} ou None}`.

## 5. L'analyste des joueurs (`agents/analyste_joueurs.py`)

```python
NOM = "Analyste des joueurs"
def analyser(campagne, demande=None, echanges=None) -> dict
```

- `echanges` : liste `{"question", "reponse"}` de la discussion déjà eue avec le MJ (vide au 1er appel).
- Renvoie `{"questions": [...], "predictions": [...]}` ; une question est un texte ou `{"texte", "options"}`. Si `questions` n'est pas vide, l'orchestrateur
  s'arrête, pose les questions au MJ, puis rappelle `analyser` avec les échanges. Deux tours de
  questions au plus (compté en code) ; au dernier appel, les nouvelles questions sont ignorées.
- Une prédiction : `{"titre", "resume", "joueurs": ["Brannoc"], "priorite": "haute | moyenne | basse",
  "sources": [{"fichier", "extrait"}], "contraintes": ["..."], "cible": "le lieu, PNJ ou objet visé",
  "fiche_mj": true}` (`fiche_mj` : le MJ a déjà une fiche sur la cible). Les `id` sont ajoutés par l'état.
- Champs facultatifs du résultat : `alertes` (gardées dans l'état). Une source peut avoir
  `"fichier": "reponse_mj"` : une phrase du MJ, pas un fichier.
- Une analyse ratée lève `agents.analyste_monde.ErreurAnalyse` ou laisse passer `ErreurLLM`.
- Tant que ce fichier n'existe pas, l'orchestrateur ne propose pas cet agent.

## 6. Qui décide quoi

| Décision | Par qui |
|---|---|
| Quel agent travaille ensuite, sur quelle zone, quand demander au MJ, quand s'arrêter | Orchestrateur (LLM) |
| Que faire quand la demande du MJ cite un mort ou un banni, ou contredit ses notes | le code (recherche de mots) ou le Gardien le repère, le code pose la question, le MJ tranche |
| Que faire après un refus du MJ (nouvel essai, autre sujet, fin) | Orchestrateur (LLM) |
| Quoi inventer | Créateur (LLM) |
| La création est-elle acceptable | Gardien (LLM), après un premier contrôle en code |
| Quelle version retenir pour une contradiction | le MJ, sur question ; le Gardien rédige la correction |
| Lancer le gardien après **chaque** création, relancer le créateur (3 essais au plus) | code |
| Vérification légère ou complète (un élément connu des notes est-il cité ?) | code |
| Donner la proposition au MJ, écrire ou non dans les notes | code, puis clic du MJ |
| Plafonds de tokens, d'appels et de décisions | code |

La paire créateur / gardien est le pattern **Self-Critique** (un second agent critique). L'orchestrateur
est un **Superviseur** qui lit un état partagé (**Blackboard**). Après 3 essais refusés, la proposition
part au MJ avec `problemes_restants`. Budget dépassé pendant une création : la dernière version
part au MJ avec ses problèmes restants ; sinon statut `arrete`. Dans tous les cas, rien n'est écrit.

L'analyse du monde est réutilisée tant que les notes n'ont pas changé (empreinte des fichiers calculée
en code) : une trace `INFO` « Analyse réutilisée » le signale, et l'appel ne coûte aucun token.

## 7. Les traces

L'interface écoute avec `common.traces.definir_ecouteur(fonction)`. Chaque événement contient
`heure`, `agent`, `type`, `texte`, et pour `LLM` : `prompt_tokens`, `completion_tokens`.

| `type` | Quand |
|---|---|
| `DÉCISION` | l'orchestrateur choisit la suite ; champs en plus : `outil`, `raison` |
| `HUMAIN` | réponse du MJ, émise par `repondre` : **l'interface ne doit pas la tracer une deuxième fois** |
| `DEMANDE`, `PENSÉE`, `ACTION`, `OBSERVATION`, `RÉPONSE`, `LLM`, `INFO` | types du kit, inchangés |

Noms d'agents : `Orchestrateur`, `Analyste du monde`, `Analyste des joueurs`, `Créateur`, `Gardien`, `MJ`.
