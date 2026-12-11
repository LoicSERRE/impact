# Choix des outils

`impact` assemble des outils existants plutôt que d'en adopter un seul : aucun ne répondait seul à « si je change ce champ ou cette route, quels fichiers dois-je modifier, y compris dans un autre langage ou un autre dépôt ».

## Qui couvre quoi

```mermaid
flowchart LR
    subgraph Questions
        Q1["Quel code SQL<br/>utilise cette colonne ?"]
        Q2["Quel code TS utilise<br/>ce champ Prisma ?"]
        Q3["Qui appelle cette route,<br/>dans quel dépôt ?"]
        Q4["Qui importe ce fichier ?"]
        Q5["Quelle règle vise<br/>un préfixe de route ?"]
    end
    subgraph Outils
        SG["sqlglot"]
        PC["schéma Prisma +<br/>détection des requêtes"]
        CS["Code System Graph"]
        DC["dependency-cruiser +<br/>ast Python"]
        GG["git grep"]
    end
    Q1 --> SG
    Q2 --> PC
    Q2 --> GG
    Q3 --> CS
    Q3 --> GG
    Q4 --> DC
    Q5 --> GG
```

## Mesures sur finalibaba-selfhosted

Deux changements de référence, avec une liste de fichiers établie à la main :

- **(a)** renommer `Account.syncId` : 16 fichiers à modifier, dont un noyau critique de 4 (`schema.prisma` et 3 fichiers Python en SQL brut) et 10 fichiers TS ; 10 fichiers homonymes qui ne parlent que de `Transaction.syncId`.
- **(b)** changer `/api/alerts/check` : noyau critique de 4 fichiers, dont `proxy.ts` (exemption d'authentification par préfixe).

| Approche | (a) noyau critique (4) | (a) fichiers TS (10) | (b) noyau critique (4) | Plusieurs dépôts |
|---|---|---|---|---|
| `tsc` après renommage | 1 (schéma) | 4 | 0 | non |
| `grep -w syncId` | 4, mêlés aux 10 homonymes | 9 (rate `app/analytics/page.tsx`, qui ne contient pas le mot) | 4 si l'on pense à chercher le préfixe dans `proxy.ts` | à la main |
| codebase-memory-mcp | 1 | 0 | 3 (requête Cypher) | oui |
| Code System Graph seul | 0, couverture déclarée « suffisante » | 0 | 3 | oui |
| GitNexus | 0 | 8, au niveau du modèle (33 fichiers signalés) | 1 | fonction payante |
| Archify | 0 | 0 | non modélisé | non |
| **impact** | **4, tous « à modifier »** | **10** (8 « à modifier », 2 « à vérifier ») | **4** (3 « à modifier », `proxy.ts` « à vérifier ») | **oui** |

Côté homonymes, `impact` ne classe aucun des 10 fichiers `Transaction.syncId` en « à modifier » : 6 sont rangés en homonymes ou références, 4 restent « à vérifier ».

```mermaid
xychart-beta
    title "Cas (a) : fichiers TS à modifier trouvés, sur 10"
    x-axis ["tsc", "grep", "cbm", "CSG", "GitNexus", "Archify", "impact"]
    y-axis "fichiers" 0 --> 10
    bar [4, 9, 0, 0, 8, 0, 10]
```

GitNexus atteint 8 en signalant tout fichier qui touche le modèle `account` : 33 fichiers au total, sans distinguer le champ.

## Pourquoi pas un seul outil

```mermaid
flowchart TB
    subgraph Angles morts
        A1["SQL brut dans des chaînes :<br/>aucun graphe de code ne relie<br/>une requête psycopg2 à une colonne"]
        A2["Prisma 7 : tsc accepte un champ supprimé<br/>dans un select ou where écrit en ligne<br/>(typé never)"]
        A3["Règles sur un préfixe :<br/>regex d'auth, proxy, service worker"]
        A4["Homonymes : même nom de champ<br/>dans deux modèles"]
    end
    A1 --> R1["sqlglot + attribution de table"]
    A2 --> R2["détection des requêtes Prisma<br/>+ propagation par les types"]
    A3 --> R3["recherche des préfixes parents<br/>en forme simple et regex"]
    A4 --> R4["appel Prisma le plus proche,<br/>propriétaire de la ligne"]
```

## Où sert chaque outil aujourd'hui

Sur les cibles colonne et route, GitNexus, codebase-memory-mcp et Archify n'apportaient rien de plus (tableau ci-dessus). Ils ont chacun leur place ailleurs :

| Outil | Rôle dans impact | Pourquoi lui |
|---|---|---|
| Code System Graph | routes HTTP (requêtes et site), services déployés | liens appelant → handler entre dépôts, préfixes de routeur |
| dependency-cruiser + `ast` | cible fichier, pages fichiers et bibliothèques | graphe d'imports exact, alias `tsconfig` |
| sqlglot + schéma Prisma | cible colonne, page base de données | SQL brut rattaché à sa table |
| codebase-memory-mcp | cible symbole, vue d'ensemble (taille du graphe, fonctions les plus appelées) | graphe d'appels rapide (1,5 s), MIT |
| GitNexus | cible symbole (recoupement), page graphe d'appels | zones fonctionnelles et flux d'exécution, confiance par lien |
| Archify | rendu de l'ERD et du diagramme d'architecture, page analyse du code | rendu de qualité et analyse statique ; la rédaction par IA est remplacée par une description générée depuis le code |

Sur `getViewContext` (finalibaba), codebase-memory-mcp et GitNexus trouvent les mêmes 6 appelants directs.
