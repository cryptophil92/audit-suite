# Vérifier les prérequis

Pour une première installation, commencez par le [diagnostic guidé hors ligne](DIAGNOSTIC.md). Le diagnostic général ci-dessous détaille les dépendances du socle. L’aperçu indique ce que la machine pourrait réaliser pour une sélection donnée. Ces commandes ne lancent aucun module.

## 1. Le socle est-il disponible ?

```bash
bash bin/check_deps.sh
```

Le socle comprend `jq`, GNU `timeout`, `tar` et `gzip`. Une commande manquante bloque le diagnostic. Par défaut, le script n’installe rien. Avec l’option interactive `--install`, il propose les éléments manquants du socle et vérifie à nouveau leur présence après chaque série de réponses. Un refus ou un échec laisse le diagnostic en échec si un élément manque encore.

Le diagnostic exige Python 3 pour contrôler les versions de Python, d’Expat et de `jq`. L’absence de Python, un seuil non atteint ou une version non vérifiable bloque ce diagnostic. Consultez les [versions de référence et les limites de la revue](DEPENDENCY_MAINTENANCE.md).

Le message `SOCLE` indique que les commandes de base sont présentes. Les outils des modules, la détection locale et l’interface restent à examiner séparément.

## 2. Quels contrôles seraient réalisables ?

```bash
bash audit.sh --dry-run \
  --targets 127.0.0.1 \
  --categories 10_network_discovery.sh \
  --run-id APERCU_LOCAL
```

Cet aperçu vérifie le socle et les besoins liés au profil, aux options et aux contrôles retenus. Le contrôle des versions de `check_deps.sh` reste une étape distincte. Un problème de catalogue, un nom déjà pris ou un socle incomplet peut arrêter la préparation avant l’affichage du plan.

| État | Comment le lire |
|---|---|
| `OK` | L’élément indiqué est disponible. |
| `INFO` | Une fonction annexe manque ou sa version est insuffisante. |
| `DÉGRADÉ` | Une capacité manque. Lisez la limite indiquée pour l’environnement ou le contrôle concerné. |
| `LIMITÉ` | Un contrôle couvre seulement une partie de son objectif, ou le plan global serait partiel. |
| `IGNORÉ` | Une dépendance ou une information nécessaire manque. Le contrôle serait ignoré. |
| `DÉSACTIVÉ` | Une option exclut le contrôle. |
| `INDISPONIBLE` | Un module est indisponible, ou aucun contrôle de la sélection ne peut démarrer. |
| `BLOQUANT` ou `ARRÊT` | Corrigez le problème signalé avant de poursuivre. |
| `PRÊT` | Les prérequis des contrôles sélectionnés sont disponibles. |

**Si aucun contrôle n’est réalisable**, le diagnostic affiche `INDISPONIBLE`. Un aperçu valide peut tout de même afficher le plan et retourner `0`. Le lanceur refuse une exécution réelle dans cet état, avant de créer les dossiers.

**Si seule une partie est réalisable**, le diagnostic affiche `LIMITÉ`. Un contrôle ignoré apparaîtra comme `skipped` dans le bilan. Un mélange de contrôles terminés et ignorés donne un état global `partial` en l’absence d’échec ou d’interruption. Voir les [états et codes de sortie](CLI_ARGS.md).

Le compteur des contrôles dégradés exclut les avertissements généraux liés à la plateforme et à la commande `ip`. Sans `ip`, l’interface et la plage locale ne sont pas détectées automatiquement. Dans tous les cas, les cibles doivent être fournies explicitement.

## Consulter les données locales

```bash
bash bin/status_json.sh
bash bin/modules_json.sh
```

La première commande décrit les capacités générales. La seconde présente le [catalogue](MODULE_CATALOG.md), ses prérequis et ses limites. Le [plan JSON](PLAN_JSON.md) indique les contrôles demandés. Seul l’aperçu du lanceur rapproche cette demande des capacités locales.

Les tests du diagnostic utilisent des doubles et des absences simulées. Ils vérifient les messages et les décisions du lanceur. Ils ne mesurent pas la couverture réelle d’un environnement.
