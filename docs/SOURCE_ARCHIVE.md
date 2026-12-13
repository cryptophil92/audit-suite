# Vérifier le ZIP des sources

Le ZIP de livraison contient le programme et ses fichiers suivis dans Git.
Il se distingue de l’[archive privée d’un audit](REPORT_PACK.md), qui peut
contenir des résultats sensibles. Exécutez le vérificateur depuis un dépôt
local de confiance, avec Git et Python 3.12 ou ultérieur. Il ne lance pas
le programme, ne décompresse rien sur disque et ne consulte pas GitHub.

## Créer et contrôler la version candidate

Le dépôt impose les fins de ligne LF aux fichiers texte, y compris les guides et les fichiers de version. Sous Windows, conservez également les deux options Git indiquées ci-dessous pour obtenir un ZIP fidèle au contenu des objets Git.

Depuis la racine du dépôt, choisissez explicitement la révision déjà relue.
Dans cet exemple, le tag local `v0.3.0-rc.2` doit exister. Vous pouvez
aussi utiliser directement l’identifiant complet du commit approuvé.

```bash
revision=$(git rev-parse --verify 'v0.3.0-rc.2^{commit}') || exit 1
archive=../audit-suite-0.3.0-rc.2.zip
git -c core.autocrlf=false -c core.eol=lf archive --format=zip \
  --prefix=audit-suite-0.3.0-rc.2/ --output="$archive" "$revision" &&
python3 bin/check_source_archive.py "$archive" \
  --revision "$revision" --expected-version 0.3.0-rc.2
```

Le paramètre `core.autocrlf=false` s’applique à cette seule commande et
conserve les fins de ligne des objets Git sous Windows. Pour un ZIP déjà
reçu, exécutez uniquement le contrôle, avec un identifiant obtenu auprès
d’une source de confiance indépendante du ZIP. L’option `--repo` indique
un autre dépôt local. `--revision` est obligatoire. `--expected-version`
permet d’écarter un commit valide d’une autre version.

## Lire le résultat

En cas de succès, la commande renvoie `0` et affiche la version, le commit
résolu, le nombre de fichiers et le SHA-256 du ZIP. Conservez cette empreinte
avec la livraison. Le contenu des fichiers peut être identique même si deux
outils produisent des ZIP dont la compression et l’empreinte diffèrent.

Le contrôle compare chaque fichier au contenu Git du commit choisi et vérifie
les permissions attendues de `git archive`. Il vérifie également le préfixe,
le commentaire Git de l’archive, `VERSION` et `api/openapi.json`. Les dossiers
de résultats, les fichiers temporaires connus, les liens, les sous-modules,
les noms ambigus, les entrées absentes, ajoutées ou répétées provoquent un
refus. Les modifications locales non enregistrées n’entrent pas dans la
comparaison. Les ZIP recréés à la main ou téléchargés automatiquement par un
hébergeur peuvent avoir une autre structure.

Un refus renvoie `1` et une erreur d’arguments renvoie `2`. En cas d’échec,
écartez le ZIP et vérifiez le commit de référence puis la commande de création.
La vérification porte sur la correspondance avec le commit choisi. Elle ne
certifie ni son auteur ni l’absence de secrets dans les sources suivies.

## Tester le contrôle

`python3 tests/test_source_archive.py` crée un dépôt Git temporaire avec
des fichiers fictifs et une série de ZIP valides ou altérés. Ce test
fonctionne aussi dans le répertoire isolé de `bin/test_all.sh`.
