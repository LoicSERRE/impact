# Cible : colonne de base

```bash
impact Account.syncId       # modèle Prisma + champ
impact transactions.label   # nom de table + nom de colonne fonctionne aussi
```

## Étapes

```mermaid
flowchart TB
    T["Account.syncId"] --> R{Modèle Prisma trouvé ?<br/>par nom ou par @@map}
    R -->|oui| F["Table, colonne (@map) et nom TS du champ<br/>modèles homonymes : même nom de champ<br/>relations qui mènent au modèle"]
    R -->|non| F2["Table et colonne prises telles quelles"]
    F --> S1["1. Schéma : ligne du champ, à modifier"]
    F & F2 --> S2["2. SQL : fichiers .py, .sql, .sh<br/>analysés par sqlglot"]
    F & F2 --> S3["3. Mentions du nom : git grep -w"]
    S3 --> S4["4. Propagation par les types<br/>graphe d'imports"]
    S1 & S2 & S3 & S4 --> O[Occurrences classées]
```

## SQL : à quelle table appartient la colonne ?

Chaque chaîne SQL (littéral Python, f-string, instruction d'un fichier `.sql` ou `.sh`) est analysée par sqlglot en dialecte PostgreSQL. Les paramètres `%s`, `%(nom)s`, `$1` et `:nom` sont neutralisés avant l'analyse.

```mermaid
flowchart TB
    C[Colonne trouvée dans une requête] --> Q{Qualifiée ?<br/>a.colonne ou table.colonne}
    Q -->|oui| QA["Table résolue par l'alias : qualified"]
    Q -->|non| U{Une seule table<br/>dans la requête ?}
    U -->|oui| UA["Cette table : single-table"]
    U -->|non| SC{Une seule de ces tables<br/>a cette colonne dans le schéma ?}
    SC -->|oui| SA["Cette table : schema-resolved"]
    SC -->|non| AM["Plusieurs candidates : ambiguous, à vérifier"]
    I["INSERT INTO table (colonnes...)"] --> IA["Table de l'INSERT : insert-list"]

    QA & UA & SA & IA --> G{Table cible ?}
    G -->|oui, migration| REF[Référence]
    G -->|oui, test| TS[Tests]
    G -->|oui| MOD[À modifier]
    G -->|table d'un homonyme| HOM[Homonyme]
```

Une requête que sqlglot ne sait pas lire mais qui cite la colonne passe en **à vérifier** (« SQL non analysable »), jamais en silence.

## Code JS/TS : requête du modèle ou homonyme ?

Pour chaque ligne qui contient le nom du champ, le fichier est d'abord caractérisé par les modèles qu'il requête via le client Prisma (`.account.findMany(`, `.transaction.update(`, etc.) ou par une relation qui mène au modèle (`accounts: { ... }`).

```mermaid
flowchart TB
    L[Ligne qui cite le champ] --> CM{Commentaire ?}
    CM -->|oui| REF[Référence]
    CM -->|non| TE{Fichier de test ?}
    TE -->|oui| TS[Tests]
    TE -->|non| Q{Modèles requêtés<br/>par le fichier}
    Q -->|"cible et homonyme"| NEAR{Appel Prisma le plus proche<br/>au-dessus, 40 lignes max}
    Q -->|"cible seule"| MOD2[À modifier]
    Q -->|"homonyme seul"| HOM2[Homonyme]
    Q -->|aucun| OWN{Propriétaire visible ?<br/>interface, type, objet.champ}
    NEAR -->|"sur la cible"| MOD1[À modifier]
    NEAR -->|"sur un homonyme"| HOM1[Homonyme]
    NEAR -->|"aucun"| CHK1[À vérifier]
    OWN -->|"nom d'un homonyme"| HOM3[Homonyme]
    OWN -->|"nom de la cible"| CHK2["À vérifier : type qui porte le champ"]
    OWN -->|inconnu| CHK3["À vérifier : propriétaire inconnu"]
```

## Propagation par les types

Un fichier peut casser sans jamais écrire le nom du champ : il requête le modèle puis passe le résultat à un type qui exige ce champ.

```mermaid
flowchart LR
    TY["Type qui porte le champ<br/>ex. AnalyticsAccount.syncId"] -->|importé par| X["Fichier intermédiaire"]
    X -->|importé par| P["Fichier qui requête le modèle<br/>ex. app/analytics/page.tsx"]
    P -.->|"signalé à vérifier<br/>(2 niveaux d'imports max)"| R[Résultat]
```

## Autres fichiers

| Fichier | Classement |
|---|---|
| `.md`, `.mdx`, `.rst`, `.txt` | Référence (documentation) |
| `.prisma` | Ligne rattachée au modèle qui l'entoure : homonyme si c'est un autre modèle |
| `.py` hors SQL | Commentaire ou texte : référence ; chaîne exactement égale à la colonne (`row["syncId"]`) : à vérifier |
| Migrations (`/migrations/`) | Référence : une migration appliquée ne se modifie pas, un renommage passe par une nouvelle migration |
