# Architecture

## Modules

```mermaid
flowchart TB
    subgraph Entrée
        CLI["cli.py<br/>arguments, type de cible, rendu"]
        WS["workspace.py<br/>impact.toml ou dépôt git courant"]
    end
    subgraph Analyseurs
        COL["column.py<br/>colonne de base"]
        RT["route.py<br/>route HTTP"]
        FT["filetarget.py<br/>fichier"]
    end
    subgraph Briques
        PR["prisma.py<br/>modèles, @map, @@map, relations"]
        SQ["sqlscan.py<br/>SQL dans .py, .sql, .sh"]
        DP["deps.py<br/>imports JS/TS et Python"]
        CG["csg.py<br/>Code System Graph"]
        GU["gitutil.py<br/>ls-files, grep, clé d'état"]
    end
    subgraph Outils externes
        SG[(sqlglot)]
        DC[(dependency-cruiser)]
        CS[(csgraph 1.2.1)]
        GIT[(git)]
    end
    MD["model.py<br/>Hit, Result, groupes"]

    CLI --> WS
    CLI --> COL & RT & FT
    COL --> PR & SQ & DP & GU
    RT --> CG & GU
    FT --> DP & RT
    SQ --> SG
    DP --> DC
    CG --> CS
    GU --> GIT
    COL & RT & FT --> MD
    CLI --> MD
```

Les analyseurs ne s'appellent pas entre eux, sauf `filetarget.py`, qui délègue à `route.py` quand le fichier analysé sert une route Next.js.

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
