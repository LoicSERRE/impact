# Cible : route HTTP

```bash
impact /api/alerts/check
```

## Étapes

```mermaid
flowchart TB
    T["/api/alerts/check"] --> A["1. Code System Graph<br/>handlers et appelants, tous dépôts"]
    T --> B["2. Fichiers de route Next.js<br/>app/**/route.ts dont le chemin correspond"]
    T --> C["3. Citations du chemin : git grep"]
    T --> D["4. Règles sur un préfixe parent<br/>/api/alerts, \/api\/alerts"]
    A --> H1["handler : à modifier"]
    A --> H2["appelant : à modifier (ou tests)"]
    B --> H1
    C --> H3{Doc, commentaire, test ?}
    H3 -->|doc ou commentaire| REF[Référence]
    H3 -->|test| TS[Tests]
    H3 -->|code| H2
    D --> H4["À vérifier : auth, proxy, cache"]
```

## Pourquoi chercher les préfixes

Déplacer une route peut la faire sortir d'une règle écrite pour tout un préfixe : exemption d'authentification, proxy, cache du service worker. Ces règles ne citent jamais la route complète, et aucun graphe de code ne les relie à elle.

```mermaid
flowchart LR
    R["/api/alerts/check"] --> P1["/api/alerts"]
    P1 --> F1["forme simple : /api/alerts"]
    P1 --> F2["forme regex : \/api\/alerts"]
    F1 & F2 --> G["git grep, en excluant les lignes<br/>qui contiennent déjà /check"]
    G --> X["proxy.ts:92 : /^\/api\/alerts(?:\/.*)?$/"]
```

Les préfixes testés vont du parent direct jusqu'à deux segments (`/api/alerts` pour `/api/alerts/check`) ; `/api` seul serait trop bruyant.

## Code System Graph

```mermaid
sequenceDiagram
    participant RT as route.py
    participant CSG as csg.py
    participant Bin as csgraph 1.2.1
    participant DB as graph.db (SQLite)
    RT->>CSG: liens pour /api/alerts/check
    CSG->>Bin: --version (doit être 1.2.1)
    CSG->>CSG: manifeste généré depuis l'espace de travail
    alt clés d'état inchangées
        CSG->>DB: lecture seule
    else un dépôt a changé
        CSG->>Bin: scan
        Bin->>DB: nouveau graphe
    end
    CSG->>DB: arêtes consumes / implemented_by + preuves (fichier, ligne)
    DB-->>CSG: opérations HTTP et symboles
    CSG-->>RT: (rôle, méthode, dépôt, fichier, ligne, symbole)
```

`impact` lit directement la base SQLite de csgraph, parce que sa commande `impact` ne donne pas les fichiers et lignes des appelants. Ce format est interne : la version est épinglée et vérifiée, et un changement de structure provoque un message clair plutôt qu'un résultat faux. Sans csgraph, la commande continue avec la recherche texte et le signale dans une note.

Ce que csgraph apporte et que la recherche texte ne trouve pas : un handler derrière un préfixe de routeur (`APIRouter(prefix="/hooks")` + `@router.post("/pong")`), la méthode HTTP, et le lien entre deux dépôts séparés.
