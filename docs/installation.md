# Installation

```bash
git clone <ce dépôt> impact && cd impact
./setup.sh
```

Prérequis : Python 3.11 ou plus, Node 22 ou plus, git, curl.

## Ce que fait setup.sh

```mermaid
flowchart TB
    S([setup.sh]) --> V[".venv<br/>sqlglot 30, pytest, impact en mode éditable"]
    S --> C{vendor/csgraph présent ?}
    C -->|non| D["Télécharge csgraph 1.2.1<br/>(release GitHub de code-system-graph)"]
    D --> H{Somme SHA-256 conforme ?}
    H -->|non| X[Arrêt]
    H -->|oui| I["vendor/csgraph"]
    S --> N{vendor/depcruise présent ?}
    N -->|non| NP["npm install dependency-cruiser@18<br/>et typescript@&lt;7"]
    S --> CB["codebase-memory-mcp 0.13.0<br/>binaire, checksums.txt vérifié"]
    S --> AY["Archify 3.3.5<br/>archify.zip, SHA-256 inscrit dans le script"]
    S --> GX["GitNexus 1.6.12<br/>npm"]
    S --> L["Lien ~/.local/bin/impact"]
```

| Outil | Licence | Ce qui est utilisé | Jamais lancé |
|---|---|---|---|
| Code System Graph 1.2.1 | Apache-2.0 | `scan`, lecture de sa base | |
| dependency-cruiser 18 | MIT | graphe d'imports JSON | |
| codebase-memory-mcp 0.13.0 | MIT | `cli index_repository`, `trace_path`, `get_architecture` | `install` (modifie la config des éditeurs) |
| GitNexus 1.6.12 | PolyForm Noncommercial 1.0.0 | `analyze --index-only`, `impact`, `cypher`, `check` | `setup` (config des éditeurs), `wiki` (appelle un modèle de langage) |
| Archify 3.3.5 | Apache-2.0 | `code-analysis prepare`, `render` | rédaction des diagrammes par agent IA |

!!! warning "Licence de GitNexus"
    PolyForm Noncommercial : usage personnel ou non commercial seulement. Pour un projet commercial, `--skip gitnexus` (site) le retire ; la cible symbole garde alors codebase-memory-mcp seul. Ne pas exécuter `setup.sh` jusqu'à l'installation de GitNexus dans ce cas, ou supprimer `vendor/gitnexus`.

Le script peut être relancé : chaque étape est sautée si son résultat existe déjà.

!!! note "TypeScript 7"
    dependency-cruiser 18 ne prend pas en charge TypeScript 7.0. setup.sh installe donc une version 6 à côté de dependency-cruiser ; celle du projet analysé n'est pas touchée.

!!! warning "Somme de contrôle"
    La somme SHA-256 vient de la même release que le binaire : elle détecte un téléchargement corrompu, pas un binaire malveillant publié par l'auteur.

## Arborescence

```mermaid
flowchart LR
    R["impact/"] --> P["impact/ : code Python"]
    R --> T["tests/ : pytest"]
    R --> DOC["docs/ + mkdocs.yml : cette documentation"]
    R --> VD["vendor/ : csgraph, dependency-cruiser, codebase-memory-mcp, GitNexus, Archify (ignoré par git)"]
    R --> VE[".venv/ (ignoré par git)"]
    R --> SH["setup.sh"]
```

## Tests

```bash
.venv/bin/python -m pytest -q
```

`tests/test_synthetic.py` crée à la volée un petit dépôt contenant deux modèles avec un champ homonyme, du SQL Python, une route appelée en HTTP, une règle de préfixe et une route derrière un préfixe de routeur FastAPI. `tests/test_finalibaba.py` rejoue deux cas réels mesurés sur une copie de finalibaba-selfhosted et se saute si elle est absente (`IMPACT_EVAL_DIR`).

Chaque analyseur a été cassé volontairement une fois pour vérifier qu'au moins un test échoue : scan SQL, règles de préfixe, séparation des homonymes, propagation par les types, liens Code System Graph.
