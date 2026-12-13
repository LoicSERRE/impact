# Architecture

## Modules

```mermaid
flowchart TB
    subgraph Entrée
        CLI["cli.py<br/>arguments, type de cible, rendu, sous-commande archi"]
        WS["workspace.py<br/>impact.toml ou dépôt git courant, fichiers suivis"]
    end
    subgraph Analyseurs["Requêtes : impact &lt;cible&gt;"]
        COL["column.py<br/>colonne de base"]
        RT["route.py<br/>route HTTP"]
        FT["filetarget.py<br/>fichier"]
        SY["symbol.py<br/>fonction, classe, méthode"]
    end
    subgraph Site["Site : impact archi"]
        AR["archi/<br/>une page par source"]
    end
    subgraph Briques
        PR["prisma.py<br/>modèles, @map, @@map, relations"]
        SQ["sqlscan.py<br/>SQL dans .py, .sql, .sh"]
        DP["deps.py<br/>imports et paquets JS/TS et Python"]
        GU["gitutil.py<br/>ls-files, grep, clé d'état"]
        TL["tools.py<br/>exécution des outils, tampons"]
        CG["csg.py"]
        CB["cbm.py"]
        GN["gitnexus.py"]
        AF["archify.py"]
    end
    subgraph Outils externes
        SG[(sqlglot)]
        DC[(dependency-cruiser)]
        CS[(csgraph 1.2.1)]
        CM[(codebase-memory-mcp 0.13.0)]
        GX[(GitNexus 1.6.12)]
        AY[(Archify 3.3.5)]
        GIT[(git)]
    end
    MD["model.py<br/>Hit, Result, groupes"]

    CLI --> WS
    CLI --> COL & RT & FT & SY & AR
    COL --> PR & SQ & DP & GU
    RT --> CG & GU
    FT --> DP & RT
    SY --> CB & GN
    AR --> PR & SQ & DP & CG & CB & GN & AF
    CB & GN & AF --> TL
    SQ --> SG
    DP --> DC
    CG --> CS
    CB --> CM
    GN --> GX
    AF --> AY
    GU --> GIT
    COL & RT & FT & SY --> MD
```

Les analyseurs ne s'appellent pas entre eux, sauf `filetarget.py`, qui délègue à `route.py` quand le fichier analysé sert une route Next.js. `tools.py` porte ce qui est commun aux outils lancés en sous-processus : erreurs, lecture du JSON qu'ils écrivent, tampons de reconstruction.

### Paquet `archi/` (sous-commande `impact archi`)

| Module | Page générée | Sources |
|---|---|---|
| `archi/__init__.py` | assemblage du site, `mkdocs.yml`, page de secours quand un outil manque | |
| `archi/i18n.py` | textes du site en anglais et en français | |
| `archi/overview.py` | Vue d'ensemble | fichiers suivis, codebase-memory-mcp |
| `archi/assess.py` | Évaluer une modification | les analyseurs des requêtes, lancés sur une cible choisie par type |
| `archi/system.py` | Applications et services | Code System Graph, Archify (rendu) |
| `archi/files.py` | Fichiers et dossiers | dependency-cruiser, `ast` |
| `archi/database.py` | Base de données | schéma Prisma, sqlglot, client Prisma, Archify (rendu) |
| `archi/libraries.py` | Bibliothèques | manifestes, dependency-cruiser, `ast` |
| `archi/codeanalysis.py` | Analyse du code | Archify Code Analysis |
| `archi/callgraph.py` | Graphe d'appels | GitNexus |

## Déroulé d'un appel

```mermaid
sequenceDiagram
    actor Dev as Utilisateur
    participant CLI as cli.py
    participant WS as workspace.py
    participant Git as gitutil.py
    participant A as Analyseur
    participant Cache as ~/.cache/impact
    Dev->>CLI: impact Account.syncId
    CLI->>WS: charger l'espace de travail
    WS-->>CLI: dépôts (impact.toml ou dépôt courant)
    CLI->>Git: fichiers suivis et clé d'état de chaque dépôt
    CLI->>A: analyser la cible
    A->>Cache: index à jour pour cette clé ?
    alt clé inchangée
        Cache-->>A: graphe en cache
    else dépôt modifié
        A->>A: reconstruire (depcruise, ast, csgraph scan)
        A->>Cache: enregistrer avec la nouvelle clé
    end
    A-->>CLI: occurrences (Hit)
    CLI->>CLI: fusion par ligne, groupe le plus fort
    CLI-->>Dev: texte, --brief ou --json
```

## Modèle de données

```mermaid
classDiagram
    class Repo {
        name: str
        path: str
    }
    class Hit {
        repo: str
        path: str
        line: int
        group: str
        reason: str
        source: str
    }
    class Result {
        target: str
        kind: str
        hits: list~Hit~
        notes: list~str~
        add(hit)
        merged() list~Hit~
    }
    class Workspace {
        root: Path
        repos: list~Repo~
        cache_dir: Path
        load(start, config)$ Workspace
    }
    Workspace "1" o-- "1..*" Repo
    Result "1" o-- "*" Hit
```

`source` indique l'analyseur qui a produit l'occurrence : `prisma`, `sql`, `prisma-client`, `text`, `deps`, `csgraph`, `fs` ou `prefix`.

La cible symbole y écrit l'outil qui a trouvé l'appelant : `cbm`, `gitnexus`, ou `cbm+gitnexus` quand les deux le voient.
