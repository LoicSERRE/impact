# impact

`impact` liste ce qu'une modification à venir touche, dans un ou plusieurs dépôts, en une commande et **sans IA** : les réponses viennent du schéma Prisma, de l'analyse du SQL, des graphes d'imports, de Code System Graph, de codebase-memory-mcp, de GitNexus et de `git grep`. `impact archi` génère en plus un [site d'architecture](archi.md) complet, avec Archify pour les diagrammes.

```bash
impact Account.syncId            # une colonne : modèle Prisma ou table SQL
impact /api/alerts/check         # une route HTTP
impact lib/domain/sync-ids.ts    # un fichier
impact getViewContext            # une fonction, une classe, une méthode
impact Account.syncId --brief    # version courte, à donner à une IA
impact archi --out architecture  # site d'architecture de tout l'espace de travail
```

## Vue d'ensemble

```mermaid
flowchart LR
    U(["impact &lt;cible&gt;"]) --> K{Type de cible}
    K -->|"Table.colonne"| C[Analyse colonne]
    K -->|"/route"| R[Analyse route]
    K -->|"chemin de fichier"| F[Analyse fichier]
    K -->|"symbole"| SY[Analyse symbole]
    SY --> CB[(codebase-memory-mcp)]
    SY --> GX[(GitNexus)]

    C --> P[(Schéma Prisma)]
    C --> S[(SQL : sqlglot)]
    C --> G[(git grep)]
    C --> D[(Graphe d'imports)]
    R --> CSG[(Code System Graph)]
    R --> G
    F --> D
    F -.->|"si le fichier sert une route"| R

    C & R & F & SY --> M[Fusion et classement]
    M --> O1[Texte]
    M --> O2["--brief"]
    M --> O3["--json"]
```

## Lire le résultat

Chaque fichier trouvé est rangé dans un groupe. Les trois derniers sont repliés par défaut (`--all` pour les lister).

```mermaid
flowchart TB
    H[Occurrence trouvée] --> M1["À MODIFIER : casse ou doit changer"]
    H --> M2["À VÉRIFIER : probablement concerné"]
    H --> M3["TESTS : tests qui exercent la cible"]
    H --> M4["INDIRECTS : atteint via d'autres fichiers"]
    H --> M5["HOMONYMES : même nom, autre propriétaire"]
    H --> M6["RÉFÉRENCE : doc, commentaires, migrations appliquées"]
    classDef shown fill:#e8f0fe,stroke:#3367d6
    classDef folded fill:#f1f3f4,stroke:#9aa0a6,stroke-dasharray: 4 3
    class M1,M2,M3 shown
    class M4,M5,M6 folded
```

Quand une même ligne est trouvée par plusieurs analyseurs, le groupe le plus fort l'emporte (dans l'ordre ci-dessus).

## Exemple

```text
$ impact /api/alerts/check
impact /api/alerts/check  [route]  finalibaba  (0.2 s)

À MODIFIER (3 fichier(s))
  app/api/alerts/check/route.ts:1,99  handler Next.js de /api/alerts/check
  sync/main.py:232,233                appelle POST /api/alerts/check (_check_alerts)
  sync/sync_tr_realtime.py:153        appelle POST /api/alerts/check (_notify_and_followup)

À VÉRIFIER (1 fichier(s))
  proxy.ts:92  règle sur le préfixe /api/alerts (auth, proxy, cache ?)

TESTS (1 fichier(s))
  __tests__/proxy-matcher.test.ts:33,92  test qui cite la route
```

Temps mesurés sur un dépôt d'environ 780 fichiers : 1,4 s au premier appel, 0,2 s ensuite (index en cache).
