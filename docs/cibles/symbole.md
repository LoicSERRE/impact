# Cible : symbole

```bash
impact getViewContext       # une fonction
impact Reporter.render      # une méthode (Classe.méthode)
```

Une cible sans `/` ni extension est un symbole. Une cible avec un point est une colonne si le modèle ou la table existe dans le schéma Prisma, sinon un symbole.

## Étapes

```mermaid
flowchart TB
    T["getViewContext"] --> C["codebase-memory-mcp<br/>trace_path, appelants entrants"]
    T --> G["GitNexus<br/>impact, amont"]
    C & G --> F["fusion par fichier<br/>profondeur la plus faible"]
    F --> D{Profondeur}
    D -->|"1 : appel direct"| M[À modifier]
    D -->|"2 ou plus"| I["Indirects (repliés)"]
    D -->|fichier de test| TS[Tests]
```

La raison affichée dit dans quelle fonction se trouve l'appel, et précise « vu par cbm seul » ou « vu par gitnexus seul » quand un seul des deux outils le trouve. La ligne indiquée est celle de l'appel, pas celle de l'import.

```text
$ impact getViewContext --brief
M app/accounts/[id]/page.tsx:55 appelle getViewContext (dans AccountDetailPage)
M app/accounts/page.tsx:59 appelle getViewContext (dans AccountsPage)
M app/analytics/page.tsx:68 appelle getViewContext (dans AnalyticsPage)
M app/page.tsx:27 appelle getViewContext (dans DashboardPage)
M app/transactions/page.tsx:41 appelle getViewContext (dans TransactionsPage)
M lib/actions/palette.ts:27 appelle getViewContext (dans searchPalette)
# 6 à modifier, 0 à vérifier, 0 tests, 2 indirects, 0 homonymes, 0 références (fichiers)
```

## Index

Les deux outils indexent chaque dépôt une fois, puis seulement quand sa clé d'état change (voir [Cache et multi-dépôts](../cache.md)). L'index codebase-memory-mcp vit dans son propre cache ; celui de GitNexus dans `.gitnexus/` à la racine du dépôt, que GitNexus ajoute à `.git/info/exclude` : `git status` reste propre.

Les appels entre dépôts passent par HTTP et relèvent de la cible route ; la cible symbole reste dans le dépôt qui définit le symbole.
