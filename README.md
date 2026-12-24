# Assistant de préparation de séance pour MJ

Projet du cours « Architecture agentique & orchestrateurs d'agents IA » (Hénallux, 3e bachelier).

Un maître du jeu (MJ) novice prépare sa prochaine séance de jeu de rôle. L'assistant repère les
**zones d'ombre** de sa campagne (ce que les joueurs risquent d'explorer et qui n'est pas préparé),
propose du contenu cohérent avec le monde et les règles, et **rien n'est écrit dans les notes du MJ
sans sa validation**.

> État : l'orchestrateur, l'analyste du monde, le créateur et le gardien sont en place.

## Installation (moins de 10 minutes)

Il faut **Python 3.10 ou plus récent**. Toutes les commandes se lancent à la racine du dépôt.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows : copy .env.example .env
```

Ouvrez `.env` et collez votre clé API Groq (gratuite sur <https://console.groq.com>, menu *API Keys*).
Le fichier `.env` ne doit jamais aller sur Git : il est dans le `.gitignore`.

## Vérifier que tout marche

```bash
python scripts/verifier_llm.py           # une réponse du modèle puis un tableau de tokens
python scripts/verifier_api_regles.py    # l'API des règles D&D 5e répond
```

## Lancer l'analyste du monde

```bash
python scripts/analyser_monde.py brumeval                         # zones d'ombre de la campagne
python scripts/analyser_monde.py brumeval --demande "ils vont aller dans la forêt"
python scripts/mesurer_analyste_monde.py brumeval                 # score de la dernière analyse
python -m unittest discover tests                                 # tests sans LLM ni Internet
```

## Lancer l'analyste des joueurs

```bash
python scripts/analyser_joueurs.py brumeval                       # il pose ses questions, vous répondez
python scripts/analyser_joueurs.py brumeval --passer --mesurer    # sans répondre, avec le score
python scripts/tester_injection.py subtile                        # une note de joueur piégée
python scripts/tester_injection.py subtile --sans-protection      # la même, sans les protections
```

Les résultats vont dans `sorties/` (hors Git).

## Lancer une préparation complète dans le terminal

```bash
python scripts/preparer_seance.py brumeval "Les joueurs vont sûrement aller dans la forêt"
python scripts/mesurer_preparation.py                             # 3 exécutions : tokens, durée et coût par agent
```

L'orchestrateur choisit les agents, puis s'arrête quand le MJ doit répondre (`valider`, `refuser:raison`...).
Les notes validées vont dans `espace_mj/` (une copie, hors Git) ; `--depart` la remet à zéro.

## Structure

```
.
├── orchestrateur/        superviseur.py (LLM qui choisit), preparation.py (code, garde-fous), etat.py (état partagé)
├── agents/               un fichier par agent (analyste_monde.py, createur.py, gardien.py)
├── outils/               campagne.py (lecture contrôlée), regles.py (API D&D 5e), espace_mj.py (écriture validée)
├── evaluation/           mesure des agents contre les zones cachées
├── tests/                tests sans LLM
├── common/               kit du cours, repris tel quel (voir common/ORIGINE.md)
├── donnees/              campagnes de test fictives (voir donnees/README.md)
├── scripts/              vérification de l'installation, lancement et mesure des agents
├── docs/
│   ├── contrat_orchestrateur.md   ce que s'échangent l'orchestrateur, les agents et l'interface
│   └── journal_decisions.md   chaque choix, les options écartées, les questions de défense
├── .env.example          modèle de configuration, sans clé
└── requirements.txt
```

Prévu ensuite : `app.py` (interface Streamlit).

## Sources et données

- Code de base : kit du cours, dossier `common/` (cité dans `common/ORIGINE.md`).
- Règles : API publique [dnd5eapi.co](https://www.dnd5eapi.co), contenu SRD 5.1.
- Campagnes de test : fictives, générées par IA. Aucune donnée personnelle réelle.
