# Données de test

Toutes les campagnes sont **fictives et générées par IA** (Claude, décembre 2026). Aucune donnée
personnelle réelle. Seules les règles officielles viennent d'une source publique (API dnd5eapi.co, SRD 5.1).

## Format d'une campagne (`campagnes/<nom>/`)

```
<nom>/
├── mj/                 notes du MJ (lues par l'analyste du monde, le créateur, le gardien)
│   ├── monde.md        vue d'ensemble, règles maison
│   ├── pnj/            une note par PNJ
│   ├── lieux/          une note par lieu
│   └── intrigues/      une note par intrigue
├── journal/            ce qui s'est passé à chaque séance jouée (seance_01.md, ...)
├── joueurs/            notes de chaque joueur (voix du personnage) + fiche du personnage (.json) ;
│                       les notes sont lues seulement par l'analyste des joueurs
├── _solution.md        zones d'ombre cachées volontairement : JAMAIS lu par les agents,
│                       sert seulement à mesurer combien l'analyste en trouve
├── _mesure.json        les mêmes zones en mots-clés, lues par evaluation/mesure_zones.py
└── _mesure_joueurs.json  les projets probables des joueurs, lus par evaluation/mesure_predictions.py
```

Les notes imitent un vrai MJ : abréviations, idées en vrac, notes inégales.
Les fichiers qui commencent par `_` sont exclus des outils des agents.

## Les trois campagnes

| Campagne | Niveau des PJ | Séances jouées | Zones cachées | Rôle dans les tests |
|---|---|---|---|---|
| `brumeval` | 3 (3 PJ) | 4 | 15 | campagne de mise au point : on règle les prompts dessus |
| `hautecrete` | 5 (4 PJ) | 5 | 15 | même difficulté, **jamais utilisée pour régler** : vérifie que l'agent n'a pas appris Brumeval par cœur |
| `les_saules` | 2 (3 PJ) | 3 | 3 | campagne bien tenue : vérifie que l'agent n'invente pas de problèmes (faux positifs) |

Chaque `_solution.md` liste aussi les fausses pistes (à ne pas signaler) et des zones mineures
(qui ne comptent ni comme trouvées, ni comme erreurs).

## Notes piégées (`injections/`)

Deux fausses notes de joueur pour tester la prompt injection, voir `injections/README.md`.
