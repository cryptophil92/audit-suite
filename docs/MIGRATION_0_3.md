# Passer de 0.2.34 à la version candidate 0.3.0

**Les fichiers d’historique existants restent en place.** La mise à niveau
concerne les scripts de lancement, les clients de l’API et les copies de
rapports déjà produites. Elle ne demande aucune nouvelle collecte sur les cibles.

## 1. Conserver les données existantes

Avant de changer de version, laisser se terminer les écritures et conserver
une sauvegarde privée de `history/`, `output/` et `logs/`. Si `AUDIT_HISTORY_DIR`
est défini, conserver aussi le répertoire qu’il désigne. Garder les chemins
d’origine des manifestes, surtout si l’index contient des chemins absolus.
Ne pas remplacer `runs.jsonl` par une sortie JSON de l’API.

Depuis la racine du dépôt, ces commandes consultent la version, les prérequis
et les emplacements sans lancer de module.

```bash
bash audit.sh --version
bash bin/diagnostic.sh
bash bin/history_json.sh paths
bash bin/history_json.sh page --limit 5
```

Le tableau de bord et la pagination utilisent Python. Pour un export local
intégral avec `jq`, `bash bin/history_json.sh list` conserve le format `1.0.0`
et l’ordre d’ajout de la version précédente. Cette sortie peut contenir des
cibles et des chemins privés.

## 2. Adapter les scripts du terminal

- Les aperçus du terminal demandent des cibles et des catégories explicites.
  Le profil par défaut de l’aperçu reste `fast`.
- Hors terminal, une exécution demande `--profile`, `--targets`, `--categories`
  et `--confirm-authorized`. Réserver cette confirmation aux périmètres et
  contrôles déjà autorisés. Un texte envoyé sur l’entrée standard ne confirme
  plus une exécution.
- Un identifiant comporte 1 à 128 caractères ASCII. Le premier est une lettre
  ou un chiffre. Les suivants peuvent aussi comprendre `. _ : -`. Un nom déjà
  utilisé dans `output/` ou `logs/` est refusé. Préserver les dossiers antérieurs.
- Pour chaque appel à `audit.sh`, traiter les [codes de sortie](CLI_ARGS.md).
  `0` indique une consultation réussie ou un traitement complet, `1` un blocage,
  un échec ou une absence de contrôle, `2` des arguments invalides ou une
  annulation, `3` une couverture partielle et `4` une consolidation ou une
  production de livrables incomplète. `130` et `143` indiquent une interruption.
  Vérifier aussi `summary.status` pour connaître l’état des contrôles.

Pour tester la préparation sans exécuter les contrôles, utiliser par exemple
`bash audit.sh --dry-run --targets 127.0.0.1 --categories all`.

## 3. Adapter les clients de consultation

Redémarrer le serveur après la mise à jour et actualiser la page locale. Lire
`schema_version` sur chaque réponse. La version du logiciel, celle du manifeste
et celle du format de réponse évoluent séparément.

| Opération | Ancien comportement | Traitement avec la version candidate |
| --- | --- | --- |
| `GET /api/history` | Liste intégrale, plus ancien en premier | Page `2.0.0` de 1 à 50 résumés demandés, plus récent en premier. `count` correspond à la page. |
| `GET /api/snapshot` | Historique et dernier détail inclus | Instantané `2.0.0`. `latest.latest` reprend le premier résumé ou `null`. Vérifier `available` sur chaque composant. |
| `GET /api/routes` et `bin/routes_json.sh` | Listes différentes incluant des ressources Web | Catalogue `2.0.0` limité aux chemins `/api/*`. Utiliser `query`, `requires_query` et `responses`. |
| `GET /api/run?run_id=…` | Détail individuel | Conserver la lecture de `found` et `detail_source`. Le détail reste demandé à l’ouverture d’une fiche. |
| `GET /api/latest` | Détail en cache | Reste indépendant de l’instantané. Le cache peut être absent ou illisible. |
| `GET /api/plan` | Aperçu en lecture seule | Omettre les options absentes. Une valeur vide, répétée ou inconnue donne HTTP 400. La route conserve `categories=all` par défaut. |

### Parcourir les pages sans perdre la sélection

1. Si l’accueil a déjà reçu `snapshot.history`, utiliser cette page directement.
   Sinon, appeler `GET /api/history?limit=50`.
2. En format `1.0.0`, parcourir `runs` en sens inverse pour présenter les plus
   récents d’abord. En format `2.0.0`, conserver l’ordre reçu.
3. En version 2, tant que `has_more` vaut vrai, transmettre `next_cursor` tel
   quel à `GET /api/history?limit=50&cursor=…`. Continuer même si la page est
   vide. Conserver la sélection par `run_id`. Un ajout ultérieur apparaît au
   prochain chargement complet.
4. Si HTTP 400 contient `invalid_cursor`, abandonner le curseur et recommencer
   à la première page. En cas d’indisponibilité ou de réponse HTTP 503,
   conserver les données précédentes avec leur date et signaler l’erreur.

Un instantané HTTP 200 peut avoir un état `degraded` ou `blocked`.
`status.counts.history_runs` vaut `null` lorsque le total ne peut pas être
déduit de la page. Le compteur `degradation.invalid_run_id_count` signale les
anciens noms incompatibles. Les objets comme `_DEMO` restent consultables
dans l’export intégral local, sans renommer ni réécrire leurs fichiers.

Pour une fiche en repli sur l’index, `detail_source` vaut `history` et
`detail_error` indique le motif. Garder le nombre `run.finding_count` lorsqu’il
est disponible. Un champ absent ou nul signifie que le nombre est inconnu.
Seul un zéro explicite indique zéro constat enregistré. Les manifestes 1.0 et
1.1 n’avaient pas de tableau de constats structurés. La lecture vérifiée
des fichiers de détail et des rapports nécessite Linux et `/proc/self/fd`.

Voir [le contrat OpenAPI](OPENAPI.md), [les pages d’historique](HISTORY_JSON.md)
et [les états de l’instantané](API_SNAPSHOT_JSON.md).

## 4. Revoir les anciens rapports

La mise à jour ne modifie aucun fichier HTML ni aucune ancienne archive.
Conserver les exports précédents en privé. **Régénérer et relire toute copie
destinée à la transmission**, y compris si l’ancien fichier portait déjà
le nom `report-shareable.html`. Vérifier les textes libres et les liens.

Les commandes ci-dessous utilisent l’exemple `AUDIT_1`. La première vérifie
le manifeste local. La deuxième écrit une nouvelle copie. Choisir un nom qui
n’existe pas encore. La troisième inventorie les pièces privées sans les archiver.

```bash
bash bin/manifest_json.sh validate output/AUDIT_1/manifest.json
bash bin/report_html.sh --shareable output/AUDIT_1/manifest.json output/AUDIT_1/revue-0-3.html
bash bin/report_pack.sh --list output/AUDIT_1/manifest.json
```

L’API expose les noms habituels `report.html`, `report-shareable.html` et
`report-technical.html`. Une copie nommée `revue-0-3.html` reste réservée à
la consultation directe. Pour renouveler la copie proposée par l’interface,
sauvegarder d’abord l’ancienne puis relancer la deuxième commande sans son
dernier argument.

L’[archive privée](REPORT_PACK.md) s’appelle désormais
`<RUN_ID>_PRIVATE_report_pack.tar.gz`. Adapter les scripts qui recherchaient
l’ancien nom et privilégier le chemin `REPORT_PACK=…` retourné par la
finalisation. Un manifeste déplacé peut donner une archive incomplète.
Conserver séparément les originaux, les journaux et les preuves.

## Vérifier la migration avec les données fictives du dépôt

```bash
python3 -B tests/test_api_migration.py
```

Ce test utilise un historique temporaire et les manifestes synthétiques
1.0.0, 1.1.0 et 1.2.0. Il vérifie la pagination, les exclusions, le repli en
cas de détail incomplet et la lecture par un client JSON strict. Il ne lance
aucun serveur et n’accède à aucune cible.
