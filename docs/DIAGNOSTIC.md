# Vérifier sa première installation

Depuis la racine du dépôt sous Linux, ouvrez un terminal Bash et lancez le diagnostic local.

```bash
bash bin/diagnostic.sh
```

La vérification est **hors ligne et en lecture seule**. Elle ne demande aucune cible, ne lance aucun module, ne démarre aucun serveur et n’installe rien. Elle affiche son bilan dans le terminal, sans créer de fichier de résultats ou d’historique.

## Lire le bilan

| Rubrique | Ce que le diagnostic vérifie | Si un élément manque |
|---|---|---|
| Socle | Linux, disponibilité de Bash, GNU `timeout`, `tar` et `gzip`. Versions de Python 3, d’Expat chargé par Python et de `jq`. | Vérifiez l’environnement actif et les commandes accessibles dans `PATH`. |
| Interface locale | Socle conforme et présence de fichiers lisibles, non vides, pour l’API et la page Web. | Vérifiez le fichier signalé et l’intégrité de la copie du projet. |
| Profil exact de livraison | Vérification supplémentaire sur demande. | La mention `NON VÉRIFIÉ` est normale lors du premier diagnostic. |

Si le bilan indique **Socle conforme** et **Interface, prérequis réunis**, poursuivez avec le [premier aperçu local](LOCAL_QUICKSTART.md). La disponibilité effective du service et les prérequis propres aux contrôles sont à vérifier séparément. Consultez le [guide des prérequis](PREFLIGHT.md).

## Résoudre un blocage

- **Python absent**. Le contrôle des versions exige `python3`. Vérifiez le choix de l’environnement Python dans le terminal actuel.
- **Version illisible ou non reconnue**. Vérifiez quelle installation répond à la commande. Le diagnostic ne valide pas une version qu’il ne peut pas identifier.
- **Seuil non atteint ou branche non reconnue**. Comparez les versions affichées aux [références du projet](DEPENDENCY_MAINTENANCE.md). Python et la bibliothèque Expat qu’il charge sont contrôlés séparément.
- **Référentiel invalide**. Vérifiez que `etc/toolchain.env` provient de la même version du dépôt que `bin/check_toolchain.py`.

Après correction, relancez le diagnostic dans le même terminal. Les versions sont évaluées selon la revue datée indiquée en tête du bilan.

## Vérifier l’environnement de livraison

```bash
bash bin/diagnostic.sh --exact
```

Ce profil ajoute le contrôle complet de `bin/check_toolchain.py` avec ses options `--exact` et `--network-tools`. Il vérifie les versions imposées pour la livraison, y compris les outils de test et les dépendances transitives référencées. Les vérifications supplémentaires lisent les versions locales. Aucun périmètre réseau n’est demandé.

Une version plus récente peut satisfaire le socle et différer de la référence de livraison. Les deux résultats apparaissent séparément. Une livraison exige la conformité de l’ensemble des contrôles demandés.

## Codes de sortie

| Code | Signification |
|---|---|
| `0` | Tous les prérequis du profil demandé sont réunis. |
| `1` | Un prérequis manque ou sa version n’a pas pu être validée. |
| `2` | Argument invalide, outil incomplet ou référentiel illisible. |

L’aide `bash bin/diagnostic.sh --help` fonctionne même en l’absence de Python. Les options d’installation et les arguments de cible sont refusés.
