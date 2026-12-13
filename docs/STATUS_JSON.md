# Status JSON

`bin/status_json.sh` exporte l'état local du moteur au format JSON.

## Commande

```bash
bash bin/status_json.sh
```

## Sortie

La commande renvoie un objet JSON :

```json
{
  "kind": "audit-suite.status",
  "schema_version": "1.1.0",
  "available": true,
  "ready": true,
  "cwd": "/path/to/audit-suite",
  "checks": {
    "modules_dir_exists": true,
    "history_index_exists": false,
    "latest_exists": false
  },
  "counts": {
    "modules": 10,
    "history_runs": 0
  },
  "paths": {
    "history": "history",
    "history_index": "history/runs.jsonl",
    "history_latest": "history/latest.json"
  },
  "dependencies": {
    "required": [],
    "optional": []
  },
  "capabilities": {
    "platform": {
      "family": "linux",
      "supported": true,
      "reference": "Kali/Linux"
    },
    "environment_detection": {
      "iproute2_available": true,
      "degraded_without_iproute2": true
    },
    "api": {
      "python3_available": true,
      "minimum_version": "3.10",
      "minimum_version_met": true,
      "engine_usable_without_python": true
    },
    "privileges": {
      "raw_socket_available": false,
      "fallback": "tcp_connect_without_os_detection_and_udp"
    }
  }
}
```

## Interpréter le résultat

`available` signale la disponibilité des données. `ready` indique que la
plateforme est prise en charge, le répertoire des modules est présent, le
catalogue est utilisable et les dépendances obligatoires sont disponibles.
Le contrôle préalable évalue les dépendances propres à la sélection.

La commande complète compte les objets de l’index en flux. L’option
`--without-history` évite ce parcours et renvoie `counts.history_runs` à
`null`. Le mode interne `--for-snapshot` laisse aussi le décompte des modules
à [l’instantané](API_SNAPSHOT_JSON.md), qui réutilise le catalogue et la page
d’historique. Dans l’instantané, un catalogue sans module sélectionnable rend
`status.ready` faux.

## Notes

- La commande nécessite `jq` pour produire le JSON.
- Les capacités n’exposent ni utilisateur, ni chemin d’outil, ni interface, ni
  adresse réseau.
- `raw_socket_available` décrit la capacité courante ; les exigences précises
  par module sont dans `bin/modules_json.sh`.
- Elle respecte `AUDIT_HISTORY_DIR`.
- Elle ne modifie aucun fichier.
- Elle ne lance aucun module.
