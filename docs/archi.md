# Site d'architecture : `impact archi`

```bash
impact archi                          # site en français dans ./architecture
impact archi --lang en --out site     # en anglais, dans ./site
impact archi --skip gitnexus,archify  # sans certains outils
cd architecture && mkdocs serve       # aperçu sur http://127.0.0.1:8000
```

`impact archi` écrit un projet MkDocs complet (`mkdocs.yml` et `docs/`) qui décrit l'espace de travail courant : un dépôt, ou tous ceux d'un `impact.toml`. Chaque page vient d'un outil différent, et **aucun ne fait appel à une IA**.

| Option | Effet |
|---|---|
| `--out` | dossier du site (défaut : `./architecture`, vidé puis réécrit) |
| `--lang` | `fr` (défaut) ou `en` |
| `--skip` | outils à exclure, séparés par des virgules : `csgraph`, `archify`, `gitnexus`, `cbm`, `depcruise`, `prisma` |
| `--config` | chemin d'un `impact.toml` |

## Pages et sources

```mermaid
flowchart LR
    subgraph Outils
        CS[(Code System Graph)]
        DC[(dependency-cruiser + ast)]
        PR[(schéma Prisma + sqlglot)]
        AY[(Archify)]
        GX[(GitNexus)]
        CM[(codebase-memory-mcp)]
    end
    subgraph Pages
        P0[Vue d'ensemble]
        PA[Évaluer une modification]
        P1[Applications et services]
        P2[Fichiers et dossiers]
        P3[Base de données]
        P4[Bibliothèques]
        P5[Analyse du code]
        P6[Graphe d'appels]
    end
    CM --> P0
    CM & GX & CS & DC & PR -->|"exemples calculés"| PA
    CS --> P1
    AY -->|"rendu du diagramme d'architecture"| P1
    DC --> P2
    PR --> P3
    AY -->|"rendu de l'ERD"| P3
    DC --> P4
    AY -->|"Code Analysis"| P5
    GX --> P6
```

| Page | Contenu |
|---|---|
| Vue d'ensemble | dépôts et langages, ce que chaque outil a produit, taille du graphe de code, fonctions les plus appelées |
| Évaluer une modification | à quoi sert le site : quelle commande `impact` lancer selon ce qu'on modifie, que faire de chaque groupe du résultat, quelle page répond à quelle question, et un exemple réel par type de cible (voir ci-dessous) |
| Applications et services | services déployés (fichiers compose), appels HTTP entre eux, diagramme Archify, chaque route avec son handler et ses appelants |
| Fichiers et dossiers | imports entre dossiers de premier niveau, les 20 liens les plus lourds entre sous-dossiers, fichiers les plus importés, cycles |
| Base de données | ERD (Archify et Mermaid) tiré du schéma ; pour chaque table, les fichiers qui l'écrivent, la lisent ou l'atteignent en SQL brut |
| Bibliothèques | dépendances déclarées (`package.json`, `requirements*.txt`, `pyproject.toml`) et nombre de fichiers qui les importent ; imports non déclarés |
| Analyse du code | rapport Archify par dépôt et par langage : cycles, couplage, complexité, avec le rapport interactif complet |
| Graphe d'appels | zones fonctionnelles et flux d'exécution GitNexus, cycles |

## Exemples calculés

La page « Évaluer une modification » montre la sortie réelle d'`impact` sur le code analysé, pour une cible de chaque type, choisie sans intervention :

| Type | Cible choisie | Exemple sur finalibaba-selfhosted |
|---|---|---|
| colonne | dans la table utilisée par le plus de fichiers, le champ (hors clé, clé étrangère et horodatage) dont le nom apparaît dans le moins de fichiers, au moins 5 | `Account.holdingsStaleSince` : 3 fichiers à modifier (page, schéma, SQL de `sync/db.py`), 5 à vérifier |
| route | la route qui a le plus d'appelants | `/api/transactions/auto-categorize` : handler et deux appelants Python |
| fichier | le fichier le plus importé (hors tests et code généré) | `lib/utils/format.ts` : 101 fichiers à vérifier, 18 tests |
| symbole | la fonction la plus appelée selon codebase-memory-mcp | `getViewer` : 38 appelants directs |

Un exemple sans cible possible (pas de schéma Prisma, aucune route appelée) est remplacé par une phrase qui le dit.

## Archify sans IA

Le flux habituel d'Archify fait rédiger la description JSON d'un diagramme par un agent IA, puis la dessine. `impact archi` écrit lui-même cette description à partir du code, et ne garde d'Archify que la partie déterministe : la validation et le rendu.

```mermaid
flowchart LR
    S["schema.prisma"] --> E["description ERD<br/>(entités, clés, relations)"]
    C["Code System Graph<br/>services, appels"] --> A["description d'architecture"]
    E & A --> R["archify render"]
    R --> H["pages HTML autonomes<br/>docs/assets/"]
```

## Rattacher un fichier à un service

Les appels HTTP relient des fichiers ; le diagramme relie des services. Un fichier est placé ainsi :

```mermaid
flowchart TB
    F[Fichier appelant ou handler] --> D{Son dossier de premier niveau<br/>porte le nom d'un service déployé ?}
    D -->|oui| S1["ce service<br/>sync/main.py → sync"]
    D -->|non| A{Des services sont déployés ?}
    A -->|oui| S2["service principal du dépôt<br/>(dossier de service le plus fourni)"]
    A -->|non| S3["dossier de premier niveau"]
```

## Quand un outil manque

Un outil absent, exclu par `--skip` ou en échec ne bloque pas le site : sa page affiche un avertissement avec la raison, et la vue d'ensemble indique « non utilisé ». La commande liste ces avertissements à la fin.

## Durée

Mesuré sur finalibaba-selfhosted (environ 790 fichiers suivis, TypeScript et Python) :

| Situation | Durée | Mémoire maximale |
|---|---|---|
| Premier appel (GitNexus et codebase-memory-mcp indexent le dépôt) | 30,1 s | 1,9 Go |
| Index à jour | 16,2 s | |
| Index à jour, `--skip archify` | 9,3 s | |

Archify Code Analysis, relancé à chaque appel, prend environ 7 s ; les exemples de la page « Évaluer une modification » environ 5 s, dont 4,5 s pour l'exemple symbole (GitNexus sur une fonction appelée par 38 fichiers).
