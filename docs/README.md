# Documentation Audit Suite

## Sources de vérité

- [`ROADMAP.md`](ROADMAP.md) décrit l’état courant, les gates et l’ordre des
  prochains lots ;
- l’[issue GitHub #58](https://github.com/cryptophil92/audit-suite/issues/58)
  conserve le suivi public des jalons publiés ;
- [`PRODUCT_VISION.md`](PRODUCT_VISION.md) fixe la direction produit ;
- [`ux/UX_ROADMAP.md`](ux/UX_ROADMAP.md) détaille le chantier UX ;
- les documents datés sous [`audit/`](audit/) conservent les preuves de leur
  date et ne doivent pas être interprétés comme l’état courant.

Après une fusion qui clôt un jalon, mettre à jour la roadmap versionnée,
l’issue #58 et le registre des issues dans le même cycle de suivi.

## Commencer

- [`../README.md`](../README.md) — présentation et démarrage ;
- [`LOCAL_QUICKSTART.md`](LOCAL_QUICKSTART.md) — vérification locale sans scan ;
- [`PREFLIGHT.md`](PREFLIGHT.md) — diagnostic guidé des outils, capacités,
  privilèges et modes dégradés ;
- [`MODULE_CATALOG.md`](MODULE_CATALOG.md) — maturité, couverture, sélection
  sûre et migration du pack rapport ;
- [`CLI_ARGS.md`](CLI_ARGS.md) — arguments ;
- [`SECURITY.md`](SECURITY.md) — cadre légal et technique ;
- [`../SECURITY.md`](../SECURITY.md) — signalement responsable.

## Audit et pilotage

- [`PRODUCT_VISION.md`](PRODUCT_VISION.md) — positionnement, utilisateurs et
  non-objectifs ;
- [`PREMIUM_REPORT_SPEC.md`](PREMIUM_REPORT_SPEC.md) — contrat produit du
  rapport premium et règles de notation ;
- [`FINDINGS_CONTRACT.md`](FINDINGS_CONTRACT.md) — schéma `findings[]`,
  compatibilité et validation ;
- [`FINDINGS_ADAPTERS.md`](FINDINGS_ADAPTERS.md) — adaptation locale des
  sorties, qualification prudente et fusion atomique ;
- [`audit/REPOSITORY_INVENTORY.md`](audit/REPOSITORY_INVENTORY.md) ;
- [`audit/TECHNICAL_AUDIT_2026-07-28.md`](audit/TECHNICAL_AUDIT_2026-07-28.md) ;
- [`audit/TEST_RESULTS_2026-07-28.md`](audit/TEST_RESULTS_2026-07-28.md) ;
- [`audit/GITHUB_REPOSITORY_SETTINGS.md`](audit/GITHUB_REPOSITORY_SETTINGS.md) ;
- [`DEPENDENCY_MAINTENANCE.md`](DEPENDENCY_MAINTENANCE.md) — versions
  épinglées, surveillance Dependabot et procédure de revue ;
- [`ROADMAP.md`](ROADMAP.md) ;
- [`CROSS_PLATFORM_FEASIBILITY.md`](CROSS_PLATFORM_FEASIBILITY.md).

## UX

- [`ux/UX_AUDIT.md`](ux/UX_AUDIT.md) ;
- [`ux/USER_PERSONAS.md`](ux/USER_PERSONAS.md) ;
- [`ux/USER_JOURNEYS.md`](ux/USER_JOURNEYS.md) ;
- [`ux/INFORMATION_ARCHITECTURE.md`](ux/INFORMATION_ARCHITECTURE.md) ;
- [`ux/DESIGN_SYSTEM.md`](ux/DESIGN_SYSTEM.md) ;
- [`ux/ACCESSIBILITY.md`](ux/ACCESSIBILITY.md) ;
- [`ux/UX_ROADMAP.md`](ux/UX_ROADMAP.md) ;
- [`ux/WIREFRAMES.md`](ux/WIREFRAMES.md) ;
- [`ux/UX_DECISIONS.md`](ux/UX_DECISIONS.md).

## Moteur et résultats

- [`REPORT_SCHEMA.md`](REPORT_SCHEMA.md) ;
- [`MODULE_CATALOG.md`](MODULE_CATALOG.md) ;
- [`FINDINGS_CONTRACT.md`](FINDINGS_CONTRACT.md) ;
- [`FINDINGS_ADAPTERS.md`](FINDINGS_ADAPTERS.md) ;
- [`PREMIUM_REPORT_SPEC.md`](PREMIUM_REPORT_SPEC.md) ;
- [`RUN_HISTORY.md`](RUN_HISTORY.md) ;
- [`COMPARE_RUNS.md`](COMPARE_RUNS.md) ;
- [`HTML_REPORT.md`](HTML_REPORT.md) ;
- [`REPORT_PACK.md`](REPORT_PACK.md) ;
- [`REPORT_PIPELINE.md`](REPORT_PIPELINE.md).

## API et Web

- [`READONLY_API_SERVER.md`](READONLY_API_SERVER.md) ;
- [`OPENAPI.md`](OPENAPI.md) ;
- [`WEB_SHELL.md`](WEB_SHELL.md) ;
- [`JSON_COMMANDS.md`](JSON_COMMANDS.md).

## Documents historiques

Les documents suivants décrivent la pile de pull requests antérieure à la consolidation de juillet 2026. Ils ne doivent pas être utilisés comme base de nouveau développement :

- [`PR_STACK_MAP.md`](PR_STACK_MAP.md) ;
- [`MERGE_GUIDE.md`](MERGE_GUIDE.md) ;
- [`POST_CONSOLIDATION_ROADMAP.md`](POST_CONSOLIDATION_ROADMAP.md).
