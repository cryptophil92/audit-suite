# Contrat OpenAPI de l’API locale

[api/openapi.json](../api/openapi.json) décrit les opérations de lecture en
OpenAPI 3.0.3. `GET /api/openapi.json` expose le document avec la version de
`VERSION` et le commit courant. `GET /api/health` publie les mêmes références.

Les deux [catalogues de routes](ROUTES_JSON.md) dérivent du même document.
Le serveur conserve une liste explicite des seules commandes autorisées.
Lors d’une modification des paramètres, relancer le serveur pour actualiser
les règles de validation chargées en mémoire.

## Vérification

```bash
bash tests/test_routes_json.sh
python3 -m unittest discover -s tests -p 'test_api_*.py'
bash tests/test_api_server.sh
```

Les tests comparent tous les chemins, méthodes, paramètres obligatoires ou
facultatifs, types et codes de réponse des catalogues et du contrat. Les
ressources Web statiques sont exclues. Le test HTTP utilise uniquement la
boucle locale et des fichiers synthétiques. La vérification complète du
manifeste et des rapports requiert Linux avec `O_PATH` et `/proc/self/fd`.

Voir aussi [l’historique paginé](HISTORY_JSON.md) et
[l’instantané du tableau de bord](API_SNAPSHOT_JSON.md).
