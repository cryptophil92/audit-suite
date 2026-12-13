# Instantané du tableau de bord

`GET /api/snapshot` et `bash bin/api_snapshot_json.sh` renvoient le même objet
`audit-suite.api_snapshot`, schéma `2.0.0`. La consultation ne crée aucun audit.

## Lire les états

`generated_at` indique la date UTC de la collecte. Une réponse HTTP 200 permet
de consulter les composants disponibles, y compris si certains ont échoué.

| `state` | Interprétation et suite |
| --- | --- |
| `ready` | Les prérequis généraux et le catalogue sont disponibles. Consulter le contrôle préalable pour connaître les contrôles réellement réalisables. |
| `degraded` | Des données manquent ou des lignes de l’index ont été écartées. Lire `history.degradation` ou l’erreur du composant concerné. |
| `blocked` | Un prérequis général manque, l’état ou le catalogue est indisponible, ou aucun module n’est sélectionnable. Vérifier `status.dependencies.required`, `status.capabilities.platform` et `modules.available`. |

Le blocage est prioritaire. `degraded` vaut vrai pour les deux derniers états.
`error_count` compte les erreurs de collecte, une seule fois par source. Un
prérequis manquant peut bloquer la préparation sans erreur de collecte.

## Données renvoyées

| Composant | Contenu |
| --- | --- |
| `status` | État du moteur et dépendances. Les compteurs proviennent des deux autres sources. |
| `modules` | Catalogue local et nombre de modules sélectionnables. |
| `history` | Première [page d’historique](HISTORY_JSON.md), avec au plus 50 résumés récents. |
| `latest.latest` | Premier résumé valide de la page ou `null`. Le détail se consulte avec `GET /api/run?run_id=…`. |

Chaque composant a un booléen `available`. S’il est faux, conserver la dernière
valeur connue avec sa date ou signaler l’indisponibilité. Les tableaux vides
de secours ne prouvent pas que le catalogue ou l’historique sont vides.
`status.counts.history_runs` vaut `null` si d’autres pages existent ou si la
source est indisponible. `latest.available` reprend la disponibilité de l’index.

La version 2 remplace l’ancien historique complet et le dernier détail par ces
résumés. `latest.json` reste accessible à la demande via `GET /api/latest`.
Une erreur dans ce cache n’affecte pas l’accueil.

## Collecte

Les trois commandes de lecture travaillent en parallèle. L’état ne recompte
ni les modules ni les audits pendant la collecte. Avec GNU `timeout`, chaque
commande dispose de 11 secondes, puis d’une seconde pour s’arrêter. Le budget
HTTP global reste de 15 secondes par défaut et la limite de sortie de 1 Mio.
`jq` est nécessaire à l’agrégation. La pagination utilise Python 3.10 ou plus.
Sans cet interpréteur en ligne de commande, l’historique est indisponible et
les autres composants restent consultables.
