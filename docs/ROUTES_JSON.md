# Catalogue des routes de consultation

`bash bin/routes_json.sh` lit [le contrat OpenAPI](../api/openapi.json) avec `jq`.
La commande fonctionne sans démarrer le serveur.

```bash
bash bin/routes_json.sh | jq -r '.routes[] | [.method, .path, (.query | join(", "))] | @tsv'
```

Le schéma `2.0.0` comprend uniquement les chemins `/api/*`. Les pages HTML du
tableau de bord, les styles et le JavaScript restent servis séparément.
La route de consultation des rapports HTML appartient à l’API.

| Champ | Contenu |
| --- | --- |
| `method`, `path` | Méthode HTTP et chemin |
| `type` | `json` ou `html` pour une réponse réussie |
| `query` | Noms de tous les paramètres de requête |
| `requires_query` | Noms des paramètres obligatoires |
| `responses` | Codes HTTP documentés, sous forme de chaînes |

`GET /api/routes` renvoie les mêmes entrées avec les délais effectifs des
commandes et les limites globales du serveur. L’enveloppe HTTP porte le type
`audit-suite.api_routes`, la sortie CLI porte le type `audit-suite.routes`.
Les contraintes de valeur sont détaillées dans [OpenAPI](OPENAPI.md).
