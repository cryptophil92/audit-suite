# Archive privée de l’audit

**À conserver localement.** Le manifeste, le rapport privé, les preuves et le
journal peuvent dévoiler des adresses, des identifiants et d’autres données
sensibles. La compression ne chiffre pas les fichiers.

Pour transmettre un bilan, créez une [copie HTML à contrôler](HTML_REPORT.md)
depuis le manifeste privé avec `bin/report_html.sh --shareable`. Relisez-la
avant envoi. N’y joignez ni l’archive ni les journaux.

## Vérifier les pièces avant création

```bash
bash bin/report_pack.sh --list output/RUN_1/manifest.json
```

La commande affiche les noms relatifs et la taille de chaque pièce en octets,
sans créer d’archive. La liste peut évoluer si l’audit continue ou si le
rapport est régénéré entre les deux commandes.

## Créer le rapport et l’archive

```bash
bash bin/finalize_reports.sh output/RUN_1/manifest.json
```

Pour recréer uniquement l’archive en utilisant le rapport déjà présent, lancez
`bash bin/report_pack.sh output/RUN_1/manifest.json`. Le chemin par défaut
est `output/RUN_1/RUN_1_PRIVATE_report_pack.tar.gz`. Un deuxième argument
permet d’indiquer un autre fichier `.tar.gz`. Gardez la mention `PRIVATE`
dans son nom. En cas d’échec de compression, l’archive précédente est conservée.

## Ce qui est inclus

Le dossier `AUDIT_SUITE_REPORT_PACK_<RUN_ID>/` contient `README.txt`,
`PACK_CONTENTS.txt` avec les tailles des pièces avant compression et le
manifeste demandé. Les autres pièces sont facultatives. La commande ne les
ajoute que si le dossier du manifeste correspond au chemin et à l’identifiant
de l’audit.

- `report.html` à côté du manifeste.
- `logs/combined.log` issu du dossier `logs/<RUN_ID>` voisin de
  `output/<RUN_ID>` et déclaré dans le manifeste.
- `results/<module>/result.txt` des anciens modules et preuves directement
  citées par les constats dans un répertoire de module déclaré et non ignoré.
  Les extensions autorisées sont `txt`, `json`, `jsonl`, `xml`, `csv`,
  `gnmap` et `nmap`.

Les autres fichiers, les sous-dossiers de modules, les liens symboliques,
les anciennes archives, le relevé technique et la copie HTML à contrôler
sont exclus. Un manifeste déplacé hors de son dossier peut donc produire
une archive limitée au manifeste et aux deux fichiers de présentation.
Conservez séparément les originaux pour disposer de toutes les preuves.

Ces commandes lisent uniquement des fichiers locaux. Le module historique
`90_report_pack.sh` ne crée plus d’archive avant le manifeste. Voir le
[catalogue](MODULE_CATALOG.md).
