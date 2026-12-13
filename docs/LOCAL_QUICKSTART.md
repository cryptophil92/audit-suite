# Découvrir AUDIT-SUITE sans lancer d’audit

Ouvrez un terminal Bash à la racine du dépôt sous Linux. Les commandes de ce guide consultent l’installation et préparent des aperçus. Elles ne lancent aucun module.

## 1. Vérifier l’installation

```bash
bash audit.sh --version
bash bin/diagnostic.sh
```

Si le diagnostic affiche `BLOQUÉ`, suivez les indications du [guide de première installation](DIAGNOSTIC.md). La mention `NON VÉRIFIÉ` pour les versions exactes de livraison est normale ici. Les modules ont leurs [propres prérequis](PREFLIGHT.md).

## 2. Voir les contrôles disponibles

```bash
bash audit.sh --list-modules
```

Cette liste donne les noms sélectionnables. Le [catalogue](MODULE_CATALOG.md) explique aussi les limites de chaque contrôle. La présence d’un nom dans la liste ne garantit pas que son outil est installé.

## 3. Essayer un aperçu local

```bash
bash audit.sh --dry-run \
  --targets 127.0.0.1 \
  --categories 10_network_discovery.sh \
  --run-id APERCU_LOCAL
```

Lisez le résumé des prérequis, puis vérifiez que le plan indique une seule cible de bouclage, `127.0.0.1`. La commande s’arrête après l’aperçu. Aucun résultat n’est créé dans `output/` ou `logs/`.

- **Aucun contrôle réalisable** indique qu’il faut revoir les prérequis ou la sélection.
- **Couverture partielle** invite à lire quelles vérifications seraient limitées ou ignorées.
- **Identifiant déjà utilisé** demande de changer `APERCU_LOCAL`. Conservez les résultats existants.

## 4. Consulter le même plan en JSON

```bash
bash bin/plan_json.sh \
  --targets 127.0.0.1 \
  --categories 10_network_discovery.sh \
  --run-id APERCU_LOCAL
```

Le [plan JSON](PLAN_JSON.md) contient les paramètres et les chemins prévus. La [référence du lanceur](CLI_ARGS.md) détaille les confirmations, l’arrêt, les livrables et les codes de sortie.

## Pour aller plus loin

Le [test local](SMOKE_LOCAL.md) vérifie les sorties JSON et l’aperçu avec un historique temporaire. Le [guide de l’interface locale](READONLY_API_SERVER.md) décrit la consultation en lecture seule.
