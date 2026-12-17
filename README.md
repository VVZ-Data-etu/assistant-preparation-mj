# Assistant de préparation de séance pour MJ

Projet du cours « Architecture agentique & orchestrateurs d'agents IA » (Hénallux, 3e bachelier).

Un maître du jeu (MJ) novice prépare sa prochaine séance de jeu de rôle. L'assistant repère les
**zones d'ombre** de sa campagne (ce que les joueurs risquent d'explorer et qui n'est pas préparé),
propose du contenu cohérent avec le monde et les règles, et **rien n'est écrit dans les notes du MJ
sans sa validation**.

> État : phase 0, mise en place. Les agents arrivent dans les prochaines étapes.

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

## Structure

```
.
├── common/               kit du cours, repris tel quel (voir common/ORIGINE.md)
├── scripts/              scripts de vérification de l'installation
├── docs/
│   └── journal_decisions.md   chaque choix, les options écartées, les questions de défense
├── .env.example          modèle de configuration, sans clé
└── requirements.txt
```

Dossiers prévus ensuite : `agents/`, `outils/`, `orchestrateur/`, `donnees/` (campagnes fictives), `app.py` (interface Streamlit).

## Sources et données

- Code de base : kit du cours, dossier `common/` (cité dans `common/ORIGINE.md`).
- Règles : API publique [dnd5eapi.co](https://www.dnd5eapi.co), contenu SRD 5.1.
- Campagnes de test : fictives, générées par IA. Aucune donnée personnelle réelle.
