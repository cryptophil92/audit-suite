# Utiliser le lanceur en ligne de commande

## Préparer un aperçu

Depuis la racine du dépôt, ces commandes consultent le catalogue et vérifient un exemple local. Elles ne lancent aucun module.

```bash
bash audit.sh --help
bash audit.sh --version
bash audit.sh --list-modules
bash audit.sh --dry-run \
  --targets '127.0.0.1, 127.0.0.2' \
  --categories 10_network_discovery.sh \
  --run-id APERCU_LOCAL
```

Vérifiez les [prérequis](PREFLIGHT.md), le nombre de cibles et les contrôles retenus. L’aperçu ne réserve aucun dossier. Un aperçu valide peut signaler **zéro contrôle réalisable**. Pour obtenir les paramètres sous forme de données, consultez le [plan JSON](PLAN_JSON.md).

## Choisir explicitement le périmètre

| Argument | Comportement |
|---|---|
| `--targets` | Adresses IPv4 ou plages CIDR sur une seule ligne, séparées par des virgules ou des espaces. Aucune cible par défaut. |
| `--categories` | Un ou plusieurs noms de modules séparés par des virgules. Le choix explicite `all` retient tous les modules sélectionnables du [catalogue](MODULE_CATALOG.md). |
| `--profile` | `fast`, `full` ou `stealth`. Seul l’aperçu utilise `fast` si le profil est omis. |
| `--run-id` | Nom de l’audit. Sans nom, le lanceur en génère un à partir de la date et de l’heure UTC. |
| `--no-udp` | Désactive l’étape UDP. |
| `--no-zeek`, `--no-suricata` | Options de compatibilité, sans effet tant que ces modules sont indisponibles. |
| `--allow-public` | Les cibles publiques sont bloquées par défaut. Cette option suppose une autorisation explicite du périmètre. Elle ne confirme pas le lancement. |
| `--dry-run` | Exige les cibles et les catégories. Affiche le diagnostic et le plan, puis quitte. |

Les arguments à valeur acceptent les formes `--profile fast` et `--profile=fast`. Le nom de l’audit comporte 1 à 128 caractères ASCII et commence par une lettre ou un chiffre. Les caractères suivants peuvent aussi comprendre `.`, `_`, `:` et `-`. La règle commune est `^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$`.

Si `output/<nom>` ou `logs/<nom>` existe déjà, choisissez un autre nom. Le lanceur et les deux aperçus refusent la collision. Conservez les résultats antérieurs.

## Confirmation et annulation

**Dans un terminal**, le lanceur demande les choix manquants. Vérifiez le périmètre, les options et les limites annoncées avant la confirmation. Seul `OUI` confirme la dernière question. Une annulation ou une sélection vide arrête la préparation avant la création des dossiers.

**En automatisation**, une exécution exige les quatre arguments `--profile`, `--targets`, `--categories` et `--confirm-authorized`. Ce dernier atteste que les contrôles et les cibles sont autorisés et supprime la question interactive. Un texte envoyé sur l’entrée standard ne vaut pas confirmation. Les scripts existants qui omettent l’un de ces arguments hors terminal doivent être adaptés.

## Interrompre et retrouver les résultats

Pendant les contrôles, **Ctrl+C** (`SIGINT`) ou `SIGTERM` arrête le travail en cours et la file d’attente. Le lanceur conserve les fichiers déjà produits. Il inscrit `interrupted` dans le bilan et l’historique si leur écriture aboutit. Le contrôle interrompu figure en échec et les suivants sont ignorés. La consolidation des constats et les exports ne démarrent pas.

Le bilan `output/<nom>/manifest.json` distingue les contrôles terminés, partiels, échoués et ignorés. Un succès parmi plusieurs contrôles ignorés donne une couverture partielle. Le nombre de constats est indépendant de la couverture. Zéro constat ne permet pas de conclure à l’absence de problème.

Le terminal précise l’état du rapport HTML, de l’archive privée et de l’historique. En cas d’échec d’export, il propose la commande de reprise pour le fichier concerné. Le journal est disponible dans `logs/<nom>/combined.log`. Conservez les résultats privés localement.

## Codes de sortie de `audit.sh`

| Code | Signification |
|---|---|
| `0` | Consultation ou aperçu réussi, ou contrôles terminés avec état `success`. |
| `1` | Lancement bloqué, nom déjà pris, échec (`failed`) ou aucun contrôle réalisé (`empty`). |
| `2` | Paramètres invalides ou incomplets, annulation ou confirmation absente. |
| `3` | Couverture partielle (`partial`). |
| `4` | Consolidation des constats, bilan, export ou mise à jour de l’historique incomplets. |
| `130` / `143` | Interruption par `SIGINT` / `SIGTERM`. |

Le code `4` peut accompagner un bilan dont les contrôles ont réussi. L’état `summary.status` décrit les contrôles et le code de sortie décrit aussi la production des livrables.
