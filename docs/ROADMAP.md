# État de la version candidate

Revue du 12 décembre 2026 · `0.3.0-rc.2` · Version expérimentale non publiée.

| Domaine | Intégré dans cette version | Contrôle restant avant diffusion |
|---|---|---|
| Moteur | Préparation déclarative, arrêt de file, couverture et reprise des exports | Vérifier les automatisations qui utilisent les anciens codes |
| Interface | Exemple, diagnostic, aperçu et résultats séparés | Cinq essais de prise en main, Firefox avec NVDA et vérification humaine au zoom |
| Données | Rapport filtré, archive privée, comparaison soumise au retest | Régénérer et relire chaque copie avant transmission |
| API | Pages de 50, curseur, détails à la demande, contrat OpenAPI | Confirmer la migration des intégrations externes après les essais synthétiques |
| Maintenance | Diagnostic guidé, cache vérifié, historique des changements et ZIP contrôlés | CI sur le futur commit GitHub, validation des règles et traitement de l’historique |

Cette révision ajoute le [diagnostic sans installation](DIAGNOSTIC.md), le [guide de migration](MIGRATION_0_3.md) et le [contrôle du ZIP](SOURCE_ARCHIVE.md).

Consulter le [démarrage local](LOCAL_QUICKSTART.md), les [arguments et codes](CLI_ARGS.md),
la [recette Web](WEB_SHELL.md), le [contrat API](OPENAPI.md) et la
[maintenance des dépendances](DEPENDENCY_MAINTENANCE.md).
Une publication requiert une décision distincte. Garder les données et les preuves
sensibles hors du dépôt. Après fusion uniquement, réconcilier la version, les tickets et la livraison.

---

## Plan historique de juillet 2026

Les jalons, priorités et états qui suivent sont conservés comme historique de conception.

Cette roadmap traduit l’audit du 28 juillet 2026 et la direction produit validée
jusqu’au 30 juillet 2026. L’[issue GitHub #58](https://github.com/cryptophil92/audit-suite/issues/58)
constitue la source opérationnelle de pilotage ; le
[registre des issues](audit/ISSUE_REGISTER.md) conserve la correspondance entre
constats et actions.

## Sources de vérité

En cas d’écart entre documents, utiliser cet ordre :

1. l’état du code fusionné dans `main` et les issues GitHub ouvertes ou fermées ;
2. cette roadmap pour la séquence active et les gates ;
3. [`PRODUCT_VISION.md`](PRODUCT_VISION.md) pour la direction produit ;
4. [`ux/UX_ROADMAP.md`](ux/UX_ROADMAP.md) pour le découpage UX ;
5. les audits datés du 28 juillet 2026 comme preuves historiques, et non comme
   description de l’état courant.

L’issue #58 doit refléter cette roadmap après chaque fusion qui change un jalon.

## Cap produit

Audit Suite vise un assistant local d’audit de sécurité réseau, guidé et
agréable à utiliser. Le produit doit aider un particulier avancé, un technicien,
un administrateur ou un utilisateur accompagné à comprendre les constats,
prioriser les corrections et produire un rapport de haute qualité.

Il ne vise pas une plateforme red team, blue team, SOC ou d’exploitation
offensive. La direction complète est documentée dans
[`PRODUCT_VISION.md`](PRODUCT_VISION.md).

## Principes

- aucune correction silencieuse ;
- une branche et une pull request par lot cohérent ;
- sécurité et fiabilité avant nouvelles fonctions ;
- pas d’exécution réelle depuis le Web avant revue de sécurité dédiée ;
- tests sans scan réseau dans la CI ;
- validation réelle uniquement sur un lab autorisé ;
- pas de réécriture multiplateforme prématurée ;
- aucune note sans méthode, preuve et justification ;
- résumé utilisateur avant détail technique ;
- aucune alerte ou recommandation inventée par l’interface.

## État vérifié au 30 juillet 2026

Base vérifiée de ce lot : `main` après la fusion de la PR #81, commit
`dd13b8bcc8268b10f693df07a3e3952d772ac8ef`.

| Domaine | État | Suite |
|---|---|---|
| P0 historique public | #37 ouvert, décision privée requise | Blocage de release, aucune réécriture sans accord dédié |
| Logging, états modules, historique, API | #38 à #42 fusionnés | Maintenir les tests |
| Licence, version et procédure de release | Documentées et fusionnées | Pas de tag avant les gates P0/P1 |
| Artefacts historiques publics | Décision privée encore requise | Issue #37 |
| CI exhaustive et maintenance des actions | Runner automatique livré par #43 ; Actions épinglées et protections Dependabot activées par #44 | Surveiller les mises à jour hebdomadaires |
| Préflight agréable et actionnable | Outils, plateforme, Python, privilèges, skips et replis couverts par #47 | Valider sur Kali/lab autorisé |
| Catalogue et pipeline rapport | Maturité réelle, sélection sûre, SMB partiel et pack post-manifest livrés par #48 | Maintenir le schéma modules `1.2.0` |
| Modèle de constats et notation | #70 fermé ; premier adaptateur Nmap et fusion stricte livrés par #79 | Étendre module par module sans inventer de faille |
| Rapport premium | #71 fermé, HTML privé/partageable/technique implémenté | Valider sur cas réels et relier à #53/#54 |
| Sécurité du dashboard | Rendu DOM textuel, actifs locaux et CSP stricte livrés par #51 | Maintenir l'interdiction des sinks HTML |
| Onboarding, vues résultats et accessibilité | Documentés, non implémentés | Issues #52 à #54 |

## Séquence active

Deux volets avancent sans mélanger leurs changements dans une même PR.

### Confiance et qualité de livraison

1. décider du traitement privé de #37 ;
2. maintenir la découverte complète des tests et la politique LF livrées par
   #43 ;
3. maintenir l’épinglage des Actions et la surveillance Dependabot livrés par
   #44 ;
4. maintenir le préflight guidé, les skips et replis sûrs livrés par #47.

### Valeur utilisateur

1. maintenir le catalogue honnête et le pack canonique livrés par #48 ;
2. maintenir le rendu sûr du dashboard livré par #51 ;
3. maintenir le premier adaptateur et les règles de fusion livrés par #79 ;
4. relier historique, constats et rapports avec #53 ;
5. déployer onboarding, navigation et accessibilité avec #52 et #54 ;
6. valider les parcours avec #55.

### Prochain lot non bloqué

#53 devient le prochain lot de valeur après #79. Il doit relier historique,
constats structurés et rapports dans des vues agréables et explicites, sans
ajouter d’exécution Web. Le premier adaptateur #79 fournit des observations
Nmap déterministes sur fixtures ; les autres outils seront ajoutés
progressivement sans bloquer la construction des états vide, partiel, erreur et
résultat.

## Phase 0 — Contenir les risques

Objectif : rendre le dépôt et le chemin de démarrage sûrs.

- traiter les sorties d’audit suivies dans Git ;
- conserver un logging fichier non bloquant et tester toute future réintroduction d’un bus d’événements ;
- ajouter des gardes CI contre les artefacts runtime ;
- vérifier les canaux de signalement privé.

Critère de sortie : aucun risque P0 ouvert sans mesure temporaire documentée.

État : garde contre les nouveaux artefacts et logging non bloquant fusionnés.
L’évaluation privée et la décision sur l’historique public restent ouvertes dans
#37.

## Phase 1 — Fiabiliser le moteur

- propager les erreurs des outils ;
- distinguer succès, résultat partiel, échec et skip ;
- stabiliser Zeek/Suricata et les placeholders ;
- tester le runner avec des doubles ;
- gérer interruption, timeout et privilèges ;
- coordonner les exécutions concurrentes.

Critère de sortie : un manifest ne peut pas déclarer un succès lorsque la commande structurante a échoué.

État : contrat `success/partial/failed/skipped`, chemins concurrents et tests
du runner fusionnés. La suite couvre aussi les retours de permission et
d’interruption sans trafic réseau. Le préflight annonce le socle bloquant,
`iproute2`, Python, les dépendances de modules et les sockets brutes avant le
plan. Sans privilèges adaptés, Nmap se replie sur TCP connect, omet la
détection OS/UDP et produit un état partiel explicite. La validation Kali/lab
reste requise. Le catalogue `1.2.0` exclut désormais SNMP, Zeek, Suricata et
le module de pack obsolète des plans ; SMB annonce et enregistre sa couverture
de détection comme partielle. Le seul pack canonique est généré après le
manifest.

## Phase 2 — Stabiliser données et API

- tolérer un historique partiellement corrompu ;
- verrouiller et écrire atomiquement ;
- borner les sous-processus API ;
- restreindre l’écoute réseau ;
- unifier routes et OpenAPI ;
- ajouter pagination et diagnostic dégradé.

Critère de sortie : une entrée locale invalide ne rend pas tout le tableau de bord indisponible.

État : historique résilient, écriture atomique, écoute loopback et budgets API
fusionnés. La cohérence générée des routes et d’OpenAPI reste suivie par #50.

## Phase 3 — Installation, CI et releases

- matrice de dépendances et privilèges ;
- CI générée à partir de la liste des tests ;
- fins de lignes reproductibles ;
- mise à jour contrôlée des actions ;
- source de version unique ;
- licence Apache 2.0 et attributions tierces publiées ;
- première release documentée.

Critère de sortie : un nouveau contributeur peut installer, tester et identifier précisément la version.

État : licence, version et procédure de release fusionnées. Un runner unique
découvre 31 tests Bash, deux suites Python totalisant 17 cas et le smoke local,
soit 34/34 contrôles sur ce lot.
Un test prouve qu’un nouveau fichier conforme est inclus automatiquement, et
`.gitattributes` impose LF. Les Actions officielles sont épinglées sur des SHA
complets, leurs permissions sont minimales et Dependabot surveille les mises à
jour et vulnérabilités. Le catalogue et le status JSON exposent les exigences
et capacités non sensibles du préflight. Aucune release ne doit contourner #37
ni les P1 retenues pour la release.

## Phase 4 — Cœur produit et rapport premium

- définir un objet `findings[]` versionné ;
- distinguer observation, vulnérabilité potentielle et vulnérabilité confirmée ;
- séparer gravité, confiance et état de validation ;
- conserver preuve, source et limites ;
- noter uniquement avec une méthode traçable ;
- structurer impact, remédiation et vérification ;
- produire un résumé exécutif puis un détail technique ;
- préparer impression/PDF et anonymisation.

Critère de sortie : un constat peut être expliqué, justifié, corrigé et vérifié
sans relire les logs bruts, sans score inventé.

Spécification : [`PREMIUM_REPORT_SPEC.md`](PREMIUM_REPORT_SPEC.md).

État : contrat `findings[]` `1.0.0`, manifest `1.2.0`, validation stricte,
compatibilité `1.0.0/1.1.0` et fixtures synthétiques implémentés. Le premier
adaptateur #79 convertit uniquement les états Nmap `open` en observations
d’inventaire non notées, conserve la preuve et fusionne les tableaux de façon
atomique. Les sorties NSE, WhatWeb et les autres modules restent à couvrir. Le
rapport HTML premium privé et partageable, le tri, le plan d’action, l’annexe
et les styles d’impression sont implémentés sur données synthétiques ; la
validation utilisateur et sur rapports réels autorisés reste requise.

## Phase 5 — Expérience guidée en lecture seule

- onboarding et périmètre légal ;
- architecture de l’information ;
- états de chargement, vide, erreur et dégradation ;
- historique et rapports lisibles ;
- design system sobre ;
- responsive et accessibilité ;
- captures anonymisées et démonstration.

Critère de sortie : les tâches de consultation principales passent un test utilisateur et un audit clavier/contraste.

État : la documentation UX et le rapport premium fournissent les premiers
composants et contenus. Le socle du dashboard rend désormais les valeurs
locales comme du texte sous CSP stricte, mais reste un prototype technique sans
vues historique/constats/rapports intégrées ; #53 est le prochain lot, puis
#52, #54 et #55 complètent cette phase.

## Phase 6 — Validation réelle

- protocole Kali/lab ;
- jeu de données synthétique ;
- tests de performances ;
- revue sécurité ;
- validation de rapports ;
- documentation de support.

Critère de sortie : résultats reproductibles sur au moins un environnement Kali propre et un lab autorisé.

## Phase 7 — Multiplateforme

- isoler la détection OS et les adaptateurs d’outils ;
- valider Linux générique ;
- recommander WSL pour Windows avant un port natif ;
- étudier macOS ;
- conserver le Web comme interface locale ;
- écarter le mobile tant que la valeur et la faisabilité ne sont pas démontrées.

Critère de sortie : décision documentée par plateforme, sans dégrader Kali/Linux.

## Stratégie de versions proposée

- `0.2.x` : fiabilité et documentation de l’état actuel ;
- `0.3.0` : contrat moteur/API et modèle de constats stabilisés, toujours expérimental ;
- `0.4.0` : rapport premium et UX guidée en lecture seule validés ;
- `0.5.0` : installation et packaging reproductibles ;
- `1.0.0` : uniquement après validation sécurité, installation, support et comportement réel.

Cette proposition ne remplace pas la décision du propriétaire.

## Suivi

- Roadmap GitHub : [#58 — Professionnalisation, fiabilisation et refonte UX](https://github.com/cryptophil92/audit-suite/issues/58)
- Registre complet : [`audit/ISSUE_REGISTER.md`](audit/ISSUE_REGISTER.md)
- Audit technique : [`audit/TECHNICAL_AUDIT_2026-07-28.md`](audit/TECHNICAL_AUDIT_2026-07-28.md)
- Audit UX : [`ux/UX_AUDIT.md`](ux/UX_AUDIT.md)
- Vision produit : [`PRODUCT_VISION.md`](PRODUCT_VISION.md)
- Rapport premium : [`PREMIUM_REPORT_SPEC.md`](PREMIUM_REPORT_SPEC.md)
- Étude multiplateforme : [`CROSS_PLATFORM_FEASIBILITY.md`](CROSS_PLATFORM_FEASIBILITY.md)
