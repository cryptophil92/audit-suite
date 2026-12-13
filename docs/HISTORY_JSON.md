# Consulter l’historique

La consultation lit le répertoire défini par `AUDIT_HISTORY_DIR`, ou `history`
par défaut. Elle ne modifie aucun fichier d’audit.

## Parcourir les résumés récents

`GET /api/history` et `bash bin/history_json.sh page` renvoient l’objet
`audit-suite.history` en version `2.0.0`. Les entrées sont présentées dans
l’ordre inverse des ajouts à `runs.jsonl`. Les résumés conservent l’identifiant,
la date, le profil, l’état et les compteurs disponibles. Les cibles, les chemins
et les constats détaillés restent hors de cette liste.

```bash
page="$(bash bin/history_json.sh page --limit 50)"
jq '.runs' <<< "$page"
cursor="$(jq -r '.next_cursor // empty' <<< "$page")"
if [[ -n "$cursor" ]]; then
  bash bin/history_json.sh page --cursor "$cursor" --limit 50
fi
```

Côté HTTP, transmettre le jeton tel quel dans `GET /api/history?cursor=…&limit=50`.
La limite vaut 50 par défaut et accepte un entier de 1 à 50. `count` correspond
à la taille de la page. Continuer tant que `has_more` vaut vrai, même sur une
page vide. `next_cursor` vaut `null` à la fin.

Les ajouts survenus après la première page apparaissent au prochain chargement
sans curseur. Le jeton vérifie l’identité du fichier et les derniers octets
près de la position de reprise. Si le serveur renvoie HTTP 400 avec
`invalid_cursor`, reprendre à la première page. En cas d’indisponibilité du
stockage, la route renvoie HTTP 503 et `available: false`.

## Erreurs et identifiants anciens

Le lecteur compte les lignes vides dans `degradation.ignored_line_count`.
Les lignes JSON invalides, tronquées ou dépassant 1 Mio sont signalées dans
`degradation.invalid_line_count`. Les objets dépourvus d’identifiant compatible
sont comptés dans `degradation.invalid_run_id_count`. `error_count` additionne
les deux dernières catégories sur la page courante. Les objets complets de
l’ancien format restent consultables dans l’export intégral.

Un identifiant commence par une lettre ou un chiffre ASCII. Les caractères
suivants peuvent aussi comprendre `. _ : -`. La longueur maximale est de 128
caractères. Les pages limitent aussi la lecture à 4 096 lignes ou environ
8 Mio, aux frontières des enregistrements. Une ligne démesurée qui empêche
de trouver une frontière dans ce budget rend la source indisponible.

## Autres commandes

| Commande | Usage |
| --- | --- |
| `bash bin/history_json.sh list` | Export intégral en ordre d’ajout, compatible avec le schéma `1.0.0`. Commande par défaut. |
| `bash bin/history_json.sh run AUDIT_1` | Dernière entrée de l’index correspondant à ce nom, avec `found` et `run`. |
| `bash bin/history_json.sh latest` | Cache du dernier audit. Si le cache manque, `latest` vaut `null`. Si le JSON est invalide, `degradation.code` vaut `invalid_latest_json`. |
| `bash bin/history_json.sh paths` | Répertoire, index et cache utilisés. |

Seule la commande `page` requiert Python 3.10 ou plus. Les autres commandes
utilisent `jq`. Pour obtenir le détail vérifié, utiliser `GET /api/run?run_id=AUDIT_1`.
Avec `detail_source: history`, `run.finding_count` reste le nombre enregistré et
`detail_error` indique pourquoi le détail manque. Une valeur absente ne permet
pas de conclure à zéro constat.
