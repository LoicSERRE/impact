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
    S --> L["Lien ~/.local/bin/impact"]
```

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
    R --> VD["vendor/ : csgraph, dependency-cruiser (ignoré par git)"]
    R --> VE[".venv/ (ignoré par git)"]
    R --> SH["setup.sh"]
```

## Tests

```bash
.venv/bin/python -m pytest -q
```

`tests/test_synthetic.py` crée à la volée un petit dépôt contenant deux modèles avec un champ homonyme, du SQL Python, une route appelée en HTTP, une règle de préfixe et une route derrière un préfixe de routeur FastAPI. `tests/test_finalibaba.py` rejoue deux cas réels mesurés sur une copie de finalibaba-selfhosted et se saute si elle est absente (`IMPACT_EVAL_DIR`).

Chaque analyseur a été cassé volontairement une fois pour vérifier qu'au moins un test échoue : scan SQL, règles de préfixe, séparation des homonymes, propagation par les types, liens Code System Graph.
