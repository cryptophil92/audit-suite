# Rapports HTML locaux

Audit Suite produit des rapports autonomes depuis un `manifest.json`.
Le mode par défaut affiche toutes les données privées. Les commandes
s’exécutent depuis la racine du dépôt.

## Choisir un rapport

| Besoin | Commande | Fichier produit près du manifeste |
| --- | --- | --- |
| Examiner tous les résultats | `bash bin/report_html.sh output/AUDIT_1/manifest.json` | `report.html` privé |
| Préparer une copie à contrôler | `bash bin/report_html.sh --shareable output/AUDIT_1/manifest.json` | `report-shareable.html` |
| Consulter les modules et leurs états | `bash bin/report_html.sh --technical output/AUDIT_1/manifest.json` | `report-technical.html` privé |

Un chemin de sortie peut suivre le manifeste. Conservez des noms distincts
pour le rapport privé et la copie. Si la validation échoue, un rapport
existant reste intact.

Le script lit les [manifestes 1.0.0, 1.1.0 et 1.2.0](REPORT_SCHEMA.md).
Les deux premières versions ne contiennent pas de constats structurés.
Leur absence ne prouve pas que le périmètre est sécurisé.

## Contenu du rapport

Le rapport contient deux niveaux de lecture.

### Synthèse décisionnelle

L’état du traitement, les contrôles terminés et le nombre de constats sont
présentés séparément. Un ancien traitement marqué terminé peut ne couvrir
qu’un contrôle sur six si cinq ont été ignorés. Les contrôles partiels,
échoués, ignorés et sans état exploitable restent identifiables. Une
interruption est signalée. Sans contrôle enregistré, la couverture reste
inconnue, même si le manifeste contient des constats.

Les trois premières priorités et le plan d’action utilisent la même liste.
Elle retient les constats observés, à confirmer ou confirmés, de gravité autre
qu’informative, avec une priorité de correction ou de surveillance. Elle peut
être vide. Les informations d’inventaire, les risques acceptés, les éléments
résolus et les faux positifs restent consultables dans le détail. Aucun score
global ne résume l’audit.

### Détail technique

Chaque fiche présente l’actif, le service, le périmètre, l’observation et
l’impact possible. La gravité, la confiance et le statut de validation sont
distincts. Une note est accompagnée de sa méthode et de sa justification.
Les preuves référencées, les corrections proposées, les limites et les
vérifications restent accessibles depuis la fiche. L’annexe regroupe les
modules, les options, les chemins et l’index des preuves.

## Copie à contrôler avant transmission

**Écartez les anciennes copies.** Régénérez-les depuis le manifeste privé avec
`--shareable`. Relisez le document avant de le transmettre. L’[archive
privée](REPORT_PACK.md) et les journaux bruts doivent rester locaux.

Le masquage couvre les identifiants de l’audit, les cibles, les actifs,
leurs adresses et leurs noms d’hôtes. Il remplace les identifiants de
constats et de preuves par des alias. Il masque les chemins, la provenance
détaillée et les empreintes des preuves.

Les valeurs sensibles connues sont aussi remplacées dans les titres, observations,
impacts, remédiations et autres champs textuels. Le remplacement est littéral,
insensible à la casse et couvre leur encodage URL simple. Une référence contenant
une telle valeur est masquée entièrement et ne reste pas cliquable. Les références
non concernées, les scores, les niveaux de gravité et les actions restent lisibles.

Les alias sont déterministes pour un même ensemble d'identifiants et propres au
rapport. Ils sont attribués après le masquage pour éviter les remplacements en
cascade. Ils ne servent pas à comparer deux audits. Le manifeste source et les
rapports privés restent complets. La politique est définie dans
`core/report_privacy.jq` et les régressions dans `tests/test_report_privacy.py`.

Une adresse absente des champs structurés, une autre notation IPv6, un
encodage multiple, un secret ou une information métier peuvent rester dans
un texte libre. Les champs d’affichage mal typés sont refusés.

## Accessibilité et impression

Le rapport détaillé propose un lien d’évitement, un sommaire, des titres
hiérarchisés et des états en toutes lettres. Le focus est visible au
clavier. Les noms longs reviennent à la ligne sur mobile. Les tableaux
larges défilent indépendamment de la page. Les thèmes clair et sombre
suivent les réglages du système.

Dépliez les sections à conserver avant de lancer l’impression A4 ou
l’enregistrement PDF dans le navigateur. Relisez aussi le document final.

### Contrôle facultatif dans Chrome

Avec Node.js, Playwright et Chrome disponibles, exécutez
`node tests/browser/reports.cjs` depuis la racine du dépôt. La variable
`CHROME_CHANNEL` permet de choisir un autre canal Chromium installé.
Cette recette hors ligne génère les trois rapports depuis un exemple fictif,
vérifie les largeurs de 320 à 1 280 pixels, les identifiants longs, le zoom
CSS à 200 % et 400 %, le clavier, les contrastes et l’impression A4.
Le zoom CSS ne reproduit pas toutes les fonctions du zoom du navigateur.

## Sécurité d'affichage

Les valeurs issues du JSON sont échappées avant insertion dans le HTML via
`jq @html`. Seules les références `http://` ou `https://` deviennent des liens.
Les chemins de preuve restent du texte.

Le rapport est un fichier statique local sans JavaScript ni feuille de style
externe. Il ne lance aucun scan, ne contacte aucun service et ne dépend d’aucun
serveur.
