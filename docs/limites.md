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
- **Site d'architecture : rattachement aux services.** Un fichier va au service dont le nom est celui de son dossier de premier niveau, sinon au service principal du dépôt (voir [Site d'architecture](archi.md)). Un dépôt organisé autrement peut donner des flèches entre services approximatives ; la table des routes, elle, cite toujours les fichiers exacts.
- **Schémas plafonnés.** Mermaid devient illisible au-delà de quelques dizaines de nœuds : les liens entre sous-dossiers sont limités aux 20 plus lourds, les tableaux gardent la liste complète.
- **Index GitNexus dans le dépôt.** `.gitnexus/` est écrit à la racine de chaque dépôt analysé (exclu de git par `.git/info/exclude`). `impact` ne le supprime pas.
- **Bibliothèques Python.** Le nom importé est rapproché du nom du paquet par une petite table (`psycopg2-binary` → `psycopg2`) ; un paquet absent de cette table peut apparaître à la fois « déclaré, 0 import » et « importé, non déclaré ».
