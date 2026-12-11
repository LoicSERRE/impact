# Cache et multi-dépôts

## Quels dépôts sont analysés

```mermaid
flowchart TB
    S([Dossier courant]) --> F{impact.toml dans ce dossier<br/>ou un parent ?}
    F -->|oui| T["Dépôts listés dans [repos]<br/>chemins relatifs au fichier"]
    F -->|non| G{Dans un dépôt git ?}
    G -->|oui| O["Ce dépôt seul"]
    G -->|non| E["Erreur : ni impact.toml ni dépôt git"]
    C(["--config chemin"]) --> T
```

```toml
# impact.toml, dans le dossier parent des dépôts
[repos]
back = "api-server"
front = "web-app"
bundles = "../shared-bundles"
```

Chaque nom de dépôt préfixe les chemins dans la sortie (`back/src/routes.py:12`) dès qu'il y a plus d'un dépôt.

## Plusieurs dépôts dans le graphe HTTP

```mermaid
flowchart LR
    subgraph sync["dépôt sync"]
        A["main.py : _check_alerts<br/>requests.post(url + '/api/alerts/check')"]
    end
    subgraph app["dépôt app"]
        H["app/api/alerts/check/route.ts : POST"]
    end
    A -->|consumes| OPC["opération POST /api/alerts/check<br/>côté consommateur"]
    OPC -->|calls_remote| OPP["opération POST /api/alerts/check<br/>côté fournisseur"]
    OPP -->|implemented_by| H
```

Code System Graph relie l'appel et le handler même quand l'hôte vient d'une variable d'environnement, tant que les deux dépôts sont déclarés dans le même espace de travail.

## Invalidation du cache

Les index coûteux (graphes d'imports, graphe Code System Graph) sont stockés dans `~/.cache/impact/<identifiant de l'espace de travail>/` (ou `$XDG_CACHE_HOME/impact/`) avec la clé d'état du dépôt qui les a produits.

```mermaid
flowchart TB
    K["Clé d'état d'un dépôt = SHA-1 de :<br/>HEAD<br/>+ git status (suivis et non suivis)<br/>+ date et taille de chaque fichier modifié"] --> Q{Clé identique<br/>à celle du cache ?}
    Q -->|oui| R["Lecture du cache : environ 0,1 s"]
    Q -->|non| B["Reconstruction : environ 1 s<br/>puis enregistrement"]
```

Un commit, un changement de branche, un fichier modifié ou ajouté change la clé. Pour tout reconstruire à la main : `rm -rf ~/.cache/impact`.
