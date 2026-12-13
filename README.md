# impact

Liste ce qu'une modification à venir touche, dans un ou plusieurs dépôts, en une commande et sans IA.

```bash
impact Account.syncId            # une colonne : modèle Prisma ou table SQL
impact /api/alerts/check         # une route HTTP
impact lib/domain/sync-ids.ts    # un fichier
impact getViewContext            # une fonction, une classe, une méthode
impact archi --lang en --out site  # site d'architecture complet (tous les outils, sans IA), avec exemples d'impact
impact Account.syncId --brief    # version courte, à donner à une IA (quelques centaines de tokens)
impact Account.syncId --all      # liste aussi homonymes, références et fichiers indirects
impact Account.syncId --json     # pour un script
```

La sortie classe chaque fichier dans un groupe :

| Groupe | Sens |
|---|---|
| À MODIFIER | casse ou doit changer avec la cible |
| À VÉRIFIER | probablement concerné, à lire |
| TESTS | tests qui exercent la cible |
| INDIRECTS | atteint seulement via d'autres fichiers (replié) |
| HOMONYMES | même nom, autre propriétaire (autre table, autre modèle) (replié) |
| RÉFÉRENCE | doc, commentaires, migrations déjà appliquées (replié) |

Temps mesurés sur finalibaba-selfhosted (~780 fichiers) : 1,4 s au premier appel, 0,2 s ensuite.

## Installation

```bash
./setup.sh
```

Crée `.venv` (sqlglot, pytest) et installe dans `vendor/`, versions épinglées : `csgraph` 1.2.1 et codebase-memory-mcp 0.13.0 (sommes SHA-256 vérifiées), Archify 3.3.5 (SHA-256 inscrit dans le script), GitNexus 1.6.12, dependency-cruiser 18 avec TypeScript 6. Place la commande dans `~/.local/bin/impact`. GitNexus est sous licence PolyForm Noncommercial : voir la page Installation de la doc. Prérequis : Python 3.11+, Node 22+, git.

## Plusieurs dépôts

Sans configuration, `impact` analyse le dépôt git courant. Pour un projet en plusieurs dépôts, un `impact.toml` placé dans un dossier parent (ou passé par `--config`) les liste ; la commande le cherche en remontant depuis le dossier courant :

```toml
[repos]
back = "api-server"
front = "web-app"
bundles = "../shared-bundles"
```

## Ce que fait chaque cible

| Cible | Sources |
|---|---|
| Colonne | Schéma Prisma (`@map`, `@@map`, homonymes), SQL des fichiers `.py`, `.sql` et `.sh` analysé par sqlglot (table résolue par alias, table unique ou schéma), fichiers JS/TS qui requêtent le modèle par le client Prisma, appel Prisma le plus proche pour les fichiers qui requêtent plusieurs modèles, types qui portent le champ et fichiers qui leur passent des objets du modèle (graphe d'imports) |
| Route | Code System Graph (handlers et appelants entre dépôts, préfixes de routeur), handlers Next.js App Router par leur chemin, citations du chemin, règles sur un préfixe parent y compris sous forme de regex (`\/api\/alerts`) |
| Fichier | Imports JS/TS (dependency-cruiser, alias `tsconfig`) et Python (`ast`), directs puis indirects ; si le fichier sert une route, ses appelants HTTP |

Les index (graphe d'imports, Code System Graph) sont mis en cache dans `~/.cache/impact/` et reconstruits seulement quand un dépôt change (nouveau commit ou fichier modifié).

## Limites connues

- Les homonymes sans requête Prisma visible (paramètre `tx.syncId`, type sans nom de modèle) tombent dans « À VÉRIFIER », jamais dans « À MODIFIER ».
- Une colonne utilisée uniquement par un nom construit dynamiquement (SQL assemblé, `row[col]`) n'est pas vue.
- Une URL entièrement construite à l'exécution n'est reliée à sa route que si Code System Graph sait la résoudre ; sinon, seule la recherche texte la trouve.
- `csgraph` est épinglé en 1.2.1 : son stockage interne est lu directement, et la commande refuse une autre version.
- Avec Prisma 7, `tsc` ne signale pas un champ supprimé écrit directement dans un `select` ou un `where`. Ne pas compter sur le build seul après un renommage : c'est ce que la cible « colonne » compense.

## Documentation

Pages et schémas (Mermaid) dans `docs/`, site généré par MkDocs Material :

```bash
.venv/bin/pip install -r requirements-docs.txt
.venv/bin/mkdocs serve        # http://127.0.0.1:8000, rechargé à chaque modification
```

Site publié : <https://loicserre.github.io/impact/>. `.github/workflows/docs.yml` le redéploie à chaque push sur `main` qui touche la doc et à chaque release publiée.

Garder la doc à jour :

- `tests/test_docs.py` échoue quand le code bouge sans la doc : module absent de la page Architecture, option non documentée, groupe de sortie renommé, nouvelle source d'occurrence, version de csgraph différente entre `csg.py`, `setup.sh` et la doc, page hors navigation. Il tourne en CI à chaque push et avant chaque déploiement.
- `scripts/check-diagrams.sh` fait rendre chaque schéma Mermaid par mermaid-cli (Docker) : MkDocs ne valide pas leur syntaxe.
- Ces tests ne voient pas un changement de comportement décrit en prose (un seuil, une règle de classement) : le relire dans `docs/` fait partie de chaque release.

## Release

```bash
scripts/release.sh 0.2.0
```

Refuse de partir hors de `main`, avec des fichiers modifiés ou un `main` en retard sur GitHub. Lance les tests (dont la cohérence de la doc), le build strict du site et le rendu des schémas, puis met la version dans `pyproject.toml`, commite, tague, pousse et publie la release GitHub ; la publication redéploie le site.

## Tests

```bash
.venv/bin/python -m pytest -q
```

`tests/test_synthetic.py` crée un petit dépôt à la volée. `tests/test_finalibaba.py` rejoue les deux cas de référence mesurés sur une copie de finalibaba-selfhosted (`IMPACT_EVAL_DIR`, par défaut `~/Projets/recherches/eval`) et se saute si elle est absente.
