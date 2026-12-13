# Obtenir un aperçu JSON

`bin/plan_json.sh` vérifie les paramètres, la sélection dans le catalogue et la disponibilité du nom. Il nécessite `jq`. Il lit les métadonnées sans charger les scripts des modules, sans créer de dossiers et sans lancer d’audit.

## Vérifier deux cibles

```bash
bash bin/plan_json.sh \
  --targets '127.0.0.1, 127.0.0.2' \
  --categories 10_network_discovery.sh \
  --run-id APERCU_LOCAL
```

Le résultat attendu comporte deux entrées distinctes dans `targets` et un seul contrôle demandé.

```json
{
  "kind": "audit-suite.plan",
  "schema_version": "1.0.0",
  "run_id": "APERCU_LOCAL",
  "profile": "fast",
  "targets": ["127.0.0.1", "127.0.0.2"],
  "categories": "10_network_discovery.sh",
  "selected_modules": ["10_network_discovery.sh"],
  "options": {
    "raw": "",
    "allow_public": false,
    "no_udp": false,
    "no_zeek": false,
    "no_suricata": false
  },
  "paths": {
    "output": "output/APERCU_LOCAL",
    "logs": "logs/APERCU_LOCAL"
  }
}
```

## Interpréter le plan

- `--targets` et `--categories` sont obligatoires. Les cibles acceptent des virgules ou des espaces sur une seule ligne. Chaque élément validé conserve sa place dans le tableau.
- Le profil par défaut de l’aperçu est `fast`. Le nom est généré en UTC si `--run-id` est omis. Les mêmes [règles de nommage](CLI_ARGS.md) s’appliquent aux deux aperçus et au lanceur.
- `categories` conserve la sélection normalisée. Avec la valeur explicite `all`, `selected_modules` contient les noms sélectionnables du catalogue au moment de la demande.
- `paths` indique les destinations prévues. Si l’une existe déjà, choisissez un autre nom. L’aperçu ne réserve pas ces destinations.

Le code `0` indique que la demande a abouti. En cas d’erreur, lisez la sortie d’erreur avant de tenter de décoder le JSON. Une option invalide donne le code `2`. Un périmètre refusé, une sélection indisponible ou une collision donnent le code `1`.

L’aperçu JSON ne vérifie pas la disponibilité des outils propres à chaque contrôle. Utilisez l’[aperçu du lanceur](PREFLIGHT.md) pour connaître les contrôles réellement envisageables sur cette machine.
