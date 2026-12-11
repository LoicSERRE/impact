# Cible : fichier

```bash
impact lib/domain/sync-ids.ts
impact sync/db.py
```

## Étapes

```mermaid
flowchart TB
    T["lib/domain/sync-ids.ts"] --> L{Dans quel dépôt ?}
    L --> G["Graphe d'imports du dépôt<br/>JS/TS : dependency-cruiser<br/>Python : ast"]
    G --> R["Dépendants, jusqu'à 3 niveaux"]
    R --> D1{Niveau}
    D1 -->|1, import direct| CHK[À vérifier]
    D1 -->|2 ou 3| IND["Indirects (repliés)"]
    D1 -->|fichier de test| TS[Tests]
    T --> N{Fichier de route Next.js ?}
    N -->|oui| RT["Analyse de la route servie<br/>appelants HTTP ajoutés"]
```

## Graphes d'imports

```mermaid
flowchart LR
    subgraph JS/TS
        F1["fichiers .ts .tsx .js .jsx .mjs .cjs<br/>suivis par git, hors /generated/"] --> DC["dependency-cruiser<br/>alias tsconfig résolus"]
    end
    subgraph Python
        F2["fichiers .py"] --> AST["ast : import, from ... import<br/>résolution : dossier du fichier, puis racine"]
    end
    DC & AST --> GR["graphe fichier vers fichiers importés"]
    GR --> RV["graphe inversé : qui importe qui"]
    RV --> BFS["parcours en largeur, 3 niveaux"]
```

Un import qui sort du dépôt (`node_modules`, bibliothèque standard Python) n'apparaît pas : seuls les fichiers du dépôt comptent.
