# Comparaison de deux audits

La commande lit deux manifests et ne lance aucun scan. Les sources restent inchangées.

```bash
bash bin/compare_runs.sh output/AUDIT_1/manifest.json output/AUDIT_2/manifest.json
bash bin/compare_runs.sh --json output/AUDIT_1/manifest.json output/AUDIT_2/manifest.json
```

## Contrat et compatibilité

La sortie `audit-suite.compare` passe en **1.2.0**. Les champs de comparaison
des modules sont conservés ; les détails et compteurs des constats sont ajoutés.
Les manifests historiques sans constats restent lisibles. Les extensions
`coverage[]` du chantier hardening sont reconnues, sans importer ce chantier.

Chaque fichier doit contenir un seul objet JSON avec un `run_id` non vide.
Les tableaux présents doivent être du bon type. Les identifiants des modules,
constats, preuves d’un constat et couvertures de module doivent être uniques.
La validation porte sur les mêmes données en mémoire que la comparaison.
Une entrée invalide échoue sans produire de résultat JSON de comparaison.

**Changement de comportement** : un module `success` ou une couverture
globale `complete` ne suffit jamais à transformer un constat disparu en
résolution. Les consommateurs doivent vérifier la version et les nouveaux
motifs de comparaison ; ne pas réutiliser les anciennes conclusions implicites.

## Identité et états des constats

Le rapprochement utilise le tuple exact : identifiant du constat, identifiant
et adresse de l’actif, module source, transport et port du service.
Un changement de nom/version du service peut donc apparaître comme un contenu
modifié, tandis qu’un autre actif ou endpoint donne deux lignes distinctes.
`comparison_key` identifie ces lignes ; un même `id` réutilisé sur un autre
actif peut apparaître deux fois dans la sortie, avec des clés différentes.

| État | Sens |
| --- | --- |
| `new` | Nouveau tuple présent après. |
| `unchanged` | Même tuple et même contenu utile. |
| `changed` | Même tuple, contenu utile modifié. |
| `not_retested` | Constat disparu ou résolution déclarée sans retest suffisamment documenté. |
| `resolved` | Résultat négatif explicite et conditions de retest ci-dessous satisfaites. |

Les dates et références de collecte seules ne créent pas un changement.
Les observations, impacts, remédiations, références et limites sont comparés.
Un constat déjà résolu ou classé faux positif avant ne compte pas comme une
nouvelle amélioration. La valeur source `validation_status` reste visible :
c’est `change` qui indique la conclusion de la comparaison.

## Conditions nécessaires pour une résolution

Le constat doit être conservé dans le manifest après, avec
`validation_status: "resolved"`. Le même identifiant de contrôle, type,
catégorie, actif et service doivent être retrouvés. Il faut en plus :

- un identifiant d’actif et une adresse explicites, un module source explicite,
  et un service explicite (`null` pour un contrôle portant sur l’hôte) ;
- l’adresse IPv4 canonique de l’actif dans les cibles IPv4/CIDR des deux audits ;
- le module source présent après, `status: "success"` et `rc: 0` ;
- si `coverage` est présent, une entrée du module avec `state: "complete"`
  et `execution_status: "success"` ; aucun repli en cas d’entrée absente ;
- deux identifiants de run différents et une chronologie exploitable :
  second audit postérieur, retest commencé après le premier manifest,
  fin cohérente et antérieure ou égale au second manifest ;
- une provenance de recollecte non vide et une date de collecte cohérente ;
- au moins une preuve du même module, capturée pendant ce retest, postérieure
  au premier manifest et au plus tard à sa collecte, avec identifiant,
  chemin relatif sûr, type de référence reconnu et SHA-256 ;
- une empreinte différente de toutes les preuves du constat initial :
  renommer ou redater un ancien fichier ne suffit pas.

Les dates ISO 8601 avec `Z`, décalage `±HH:MM` et fractions de seconde sont
comparées comme des instants. Une date absente, invalide, inversée ou future
laisse le retest non établi. Les préfixes avec zéro initial et les périmètres
non IPv4 ne permettent pas de conclure à une résolution.

Une modification de périmètre n’interdit pas toute comparaison : passer d’un
CIDR au /32 de l’actif reste acceptable si ce même actif a été explicitement
retesté. Une réussite sur un autre hôte, un autre port, un protocole différent
ou une collecte partielle ne ferme pas le constat.

## Documenter un vrai retest

Après un contrôle autorisé ayant effectivement confirmé la disparition du
problème, conserver le constat d’origine dans les constats du second audit.
Préserver son identité et sa définition ; renseigner le résultat négatif,
l’observation explicative, le module, la provenance et les nouvelles preuves.
Les enregistrements complets suivent toujours
[FINDINGS_CONTRACT.md](FINDINGS_CONTRACT.md).

Extrait illustratif, à compléter avec les autres champs du constat et les
valeurs **réellement mesurées** :

```json
{
  "id": "finding.port.22",
  "asset": {"id": "asset.router", "address": "192.168.1.10"},
  "service": {"transport": "tcp", "port": 22, "name": "ssh"},
  "validation_status": "resolved",
  "source": {
    "module": "20_portscan_nmap",
    "collected_at": "2026-11-06T11:05:00Z",
    "provenance": "Retest ciblé du même équipement et de TCP/22"
  }
}
```

Cet extrait seul ne suffit pas à valider une résolution. Il manque notamment
la nouvelle preuve avec son empreinte et les dates du module.

Les adaptateurs actuels produisent des observations positives de ports ouverts ;
ils ne génèrent pas automatiquement ces résultats négatifs ciblés. La
disparition d’un port dans leurs sorties reste donc `not_retested`.
Ne pas fabriquer un enregistrement résolu à partir de cette seule absence.
Un futur adaptateur négatif devra établir explicitement ce qu’il a testé.

## Lecture des motifs et compteurs

`coverage.complete` indique ici si le retest ciblé est établi ;
`coverage.state` conserve l’état déclaré de couverture du module, ou
`not_recorded`. `coverage.reason` explique le refus ou le résultat :
`finding_absent_without_retest`, `identity_unverified`,
`check_definition_changed`, `asset_outside_declared_scope`,
`module_not_successful`, `coverage_incomplete`,
`missing_retest_provenance`, `retest_chronology_unverified`,
`missing_fresh_evidence` ou `explicit_negative_retest`.
Les références de preuves retenues sont présentes dans `coverage.evidence`.

Seuls les `resolved` comptent comme améliorations de constats.
Les nouveaux constats et hausses de gravité/validation alimentent le compteur
de régressions, qui reste un indicateur de différence, pas un score de risque.
Les états de module comparables sont `failed < partial < success`.
Ignorer ou interrompre un module n’est pas une amélioration de couverture.

## Limites de confiance

La comparaison vérifie la cohérence des données déclarées. Elle ne relance
aucun test, n’ouvre pas les chemins de preuve et n’authentifie ni les manifestes
ni le contenu associé aux empreintes. Les fichiers doivent provenir d’une
collecte de confiance. Une preuve négative identique à une ancienne preuve
est refusée par prudence.

L’identifiant d’actif doit désigner durablement le même équipement.
Une adresse IP et un identifiant dérivé de cette IP ne prouvent pas à eux seuls
l’identité physique après une réattribution DHCP. Dans ce cas, confirmer
l’identité dans la collecte avant de déclarer un retest négatif.
Une absence de preuve se traduit par une absence de conclusion.
