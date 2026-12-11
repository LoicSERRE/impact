# Limites

```mermaid
flowchart LR
    subgraph Vu["Vu par impact"]
        V1[Noms de colonnes et de routes écrits en clair]
        V2[Requêtes Prisma et SQL statique]
        V3[Imports statiques]
        V4[Routes derrière un préfixe de routeur]
    end
    subgraph NonVu["Pas vu"]
        N1["Nom construit à l'exécution<br/>row[col], f'SELECT {col}'"]
        N2["URL entièrement dynamique<br/>non résolue par csgraph"]
        N3["Import dynamique calculé"]
        N4["Usage hors des dépôts déclarés"]
    end
```

- **Homonymes sans requête visible.** Un paramètre `tx.syncId` ou un type sans nom de modèle tombe dans « à vérifier », jamais dans « à modifier ». Sur finalibaba-selfhosted, 4 fichiers homonymes sur 10 restent ainsi à trier à la main.
- **Version de csgraph épinglée.** `impact` lit la base interne de csgraph 1.2.1 ; une autre version est refusée avec un message clair. Mettre à jour demande de relancer les tests.
- **Prisma 7 et `tsc`.** Un champ supprimé écrit directement dans un `select` ou un `where` compile sans erreur (il est typé `never`). Un build vert après un renommage ne prouve rien : c'est l'une des raisons d'être de la cible « colonne ».
- **Pas d'analyse d'exécution.** Tout est statique : un chemin de code jamais écrit tel quel dans les dépôts ne sera pas trouvé.
