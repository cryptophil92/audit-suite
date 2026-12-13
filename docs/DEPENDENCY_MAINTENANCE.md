# Dépendances et revue de sécurité

Revue : **6 novembre 2026**. Cette référence est datée ; ce n'est pas une attestation d'absence de vulnérabilités sur l'hôte.

## Périmètre et versions retenues

Le moteur utilise Bash et les utilitaires système. L'API Python utilise la bibliothèque standard, le dashboard JavaScript n'a pas de dépendance npm à installer et Node sert aux tests. Il n'existe pas de graphe pip/npm applicatif à corriger dans cette branche. Les dépendances des outils externes font néanmoins partie de la revue.

| Composant | Observation initiale sur le banc / anciennes références | Version du préfixe privé | Motif |
| --- | --- | --- | --- |
| Python | 3.14.8 sur Kali ; 3.12.10 dans le travail historique | 3.12.16 | Correctifs de sécurité d'octobre 2026 ; branche maintenue |
| Expat chargé par Python | 2.8.4 système ; 2.9.0 embarqué par Python 3.12.16 | 2.10.0, lié statiquement à `pyexpat` | Quatre correctifs supplémentaires du 2 novembre |
| Node | 24.21.0 sur Kali ; ancienne référence 24.17.0 | 24.22.1 | Version de sécurité du 21 octobre |
| Ruby de WhatWeb | 3.3.8 | 3.3.13 | Correctifs Resolv et expressions régulières |
| Resolv | dépend de Ruby effectivement chargé | 0.3.2 fourni par Ruby | CVE-2026-80212 et CVE-2026-80213 |
| Addressable | 2.9.0 installé pour WhatWeb | 2.9.1 | Avis du 30 octobre, dont normalisation des chemins |
| PublicSuffix | 7.0.5 | 7.0.5 | Dépendance d'Addressable, fixée pour reproductibilité |
| Nmap | 7.991 | 7.993 | Correctifs de 7.992 et correction de régression de 7.993 |
| WhatWeb | 0.6.4 | 0.6.4 | Version conservée ; interpréteur et gems remplacés |
| jq / ShellCheck | 1.8.2 / 0.11.0 | 1.8.2 / 0.11.0 | Versions conservées et empreintes fixées |

Les versions et empreintes sont dans `etc/toolchain.env`. `.python-version` et `.nvmrc` reprennent les versions choisies. Chaque téléchargement de l'installateur est vérifié **avant extraction ou installation**. L'empreinte WhatWeb est calculée sur l'archive officielle du tag `v0.6.4`, pointant lors de la revue vers `d279d93042d034f3fd29d5a893d44ccc0595d3f8` ; elle ne constitue pas une signature indépendante de l'éditeur. Les autres empreintes proviennent des sommes officielles, des métadonnées de publication GitHub ou de RubyGems.

## Installer et vérifier

Installer dans un répertoire privé, sous Linux x86_64, depuis ce dépôt de confiance :

```bash
export AUDIT_SUITE_TOOLCHAIN_DIR="$HOME/.local/audit-suite-toolchain"
bash bin/ci_install_tools.sh --network-tools
export PATH="$AUDIT_SUITE_TOOLCHAIN_DIR/bin:$PATH"
python3 bin/check_toolchain.py --exact --network-tools --json
bash bin/test_all.sh
```

L'installation compile Python, Expat, Ruby et Nmap ; prévoir plusieurs minutes et quelques Go temporaires. Elle ne modifie pas les paquets système et ne lance aucun scan. Sans `--network-tools`, elle n'installe que Python/Expat, Node, jq et ShellCheck. `AUDIT_SUITE_BUILD_JOBS` accepte 1 à 8, avec 2 par défaut ; `CC` et `CXX` permettent de choisir un compilateur déjà présent. Utiliser un préfixe privé de confiance, sans exécuter l'installation simultanément dans ce même préfixe.

Prérequis de compilation Debian/Ubuntu : `build-essential`, `curl`, `ca-certificates`, `xz-utils`, `libssl-dev`, `libffi-dev`, `libbz2-dev`, `liblzma-dev`, `libreadline-dev`, `libsqlite3-dev`, `libyaml-dev`. Leur mise à jour reste de la responsabilité de l'image ou de l'administrateur de l'hôte. Le téléchargement d'amorçage utilise le curl de l'hôte, avec HTTPS uniquement, délais et contrôle d'empreinte ; cela ne corrige pas curl lui-même.

Le lanceur privé WhatWeb sélectionne le Ruby privé et un chemin de gems privé. Il n'utilise pas les gems du compte ou de la distribution et retire `RUBYLIB`/`RUBYOPT`. Les gems requises sont installées localement à partir des archives vérifiées ; aucune résolution implicite de version sur le réseau n'est effectuée. Les extensions facultatives de WhatWeb (MongoDB, etc.) ne sont pas installées.

`check_toolchain.py` retourne 1 pour une version sous le seuil revu, absente, illisible, en échec ou hors branche reconnue, et 2 pour une configuration invalide. `--exact` contrôle aussi Node et ShellCheck et exige les versions fixées ; `--network-tools` ajoute Nmap, WhatWeb, Ruby et les gems requises. Le contrôle porte sur les exécutables effectivement trouvés dans `PATH` et sur l'Expat réellement chargé par Python, pas seulement sur les fichiers de configuration.

`check_deps.sh` intègre le contrôle Python/Expat/jq lorsque Python est présent et recontrôle les commandes requises après une tentative d'installation. Une ancienne distribution peut donc être refusée même si toutes les commandes existent. Le diagnostic ne bloque pas automatiquement tous les points d'entrée d'Audit Suite : lancer explicitement la vérification complète avant un usage opérationnel. Un rétroportage de distribution doit être examiné à partir de sa version de paquet et de son changelog ; un simple numéro amont peut produire un refus conservateur.

La CI Ubuntu 24.04 installe le préfixe complet et vérifie ses versions avant ShellCheck et la suite découverte automatiquement. Les actions restent fixées par commit ; `upload-artifact` passe de 7.0.1 à 7.0.2 (maintenance, sans lui attribuer une CVE). Le travail CI est limité à 40 minutes. Une validation locale sous Linux ne prouve pas l'exécution de cette configuration sur GitHub.

## Sources et qualification des avis

- [Python 3.12.16](https://www.python.org/downloads/release/python-31216/) : correctifs d'octobre, dont tarfile, traitement des certificats et mise à jour d'Expat. Python seul ne suffit pas : son Expat embarqué reste 2.9.0.
- [Expat 2.10.0](https://github.com/libexpat/libexpat/releases/tag/R_2_10_0) : CVE-2026-113351, CVE-2026-115506, CVE-2026-117610 et CVE-2026-118370. Le projet traite du XML Nmap, ce qui justifie la vérification transitive.
- [Node, sécurité octobre 2026](https://nodejs.org/en/blog/vulnerability/october-2026-security-releases) et [24.22.1](https://nodejs.org/en/blog/release/v24.22.1) : correctifs DNS/TLS, HTTP et Brotli. Node est ici un outil de test ; ces avis ne prouvent pas une exposition de l'API Python.
- [Ruby 3.3.13](https://www.ruby-lang.org/en/news/2026/10/23/ruby-3-3-13-released/) : Resolv 0.3.2 et correctifs du moteur Regexp. Les CVE citées pour GitLab ne sont pas automatiquement des failles d'Audit Suite.
- [Addressable, avis](https://github.com/sporkmonger/addressable/security/advisories) et [normalisation des chemins corrigée en 2.9.1](https://github.com/sporkmonger/addressable/security/advisories/GHSA-8gmh-2hhj-2hv9). Certains autres avis concernent les templates ou des moteurs Ruby différents ; leur exploitabilité n'est pas présumée ici.
- [Nmap, changelog](https://nmap.org/changelog.html) : corrections mémoire et consommation de ressources dans DNS/NSE, restrictions de redirections de certains scripts et chargement Lua. Le confinement des destinations du projet reste nécessaire après cette mise à jour.
- [jq 1.8.2](https://github.com/jqlang/jq/releases/tag/jq-1.8.2) et [avis corrigé en 1.8.2](https://github.com/jqlang/jq/security/advisories/GHSA-cfh2-vwfq-qfmm).
- [OpenSSL, avis officiels](https://openssl-library.org/news/vulnerabilities/) : versions observées 3.6.5 côté système et 3.5.9 dans Node 24.22.1 ; à contrôler de nouveau lors de la prochaine revue.

## Limites et points restant ouverts sur l'hôte

Le préfixe privé ne remplace pas l'ensemble de Kali. Les métadonnées APT Kali ont été rafraîchies dans un répertoire isolé, avec vérification des signatures et sans installation système. Les versions candidates de Python, Node, Ruby et Nmap restaient en retard sur les versions amont ci-dessus au moment du contrôle. Ne pas mélanger les dépôts Debian et Kali pour forcer une mise à jour.

| Observation | Qualification et suite |
| --- | --- |
| curl 8.22.0 | [21 avis publiés pour cette version](https://curl.se/docs/vuln-8.22.0.html), corrigés dans 8.23.0. Outil d'amorçage, pas dépendance du moteur courant. HTTPS et empreinte réduisent certains risques de téléchargement ; les avis restent ouverts sur l'hôte. |
| zlib 1.3.2, paquet Kali révision -3 | [CVE-2026-76844](https://security-tracker.debian.org/tracker/CVE-2026-76844) et CVE-2026-85091 ; correction Debian révision -4, non proposée par le dépôt Kali contrôlé. Fonctions d'écriture `gz*` concernées ; pas de chemin d'exploitation établi dans le projet. La bibliothèque reste présente. |
| Ancien `libsnmp40t64` 5.9.4 | Paquet résiduel signalé par la comparaison. `snmpwalk` charge en réalité `libnetsnmp.so.45` du paquet `libsnmp45` 5.9.5.2+dfsg-3. Ne pas attribuer à tort les avis de l'ancienne ABI au client utilisé. |
| libxml2, tar, autres avis système | Signaux de la base Debian à trier selon fonction, rétroportage et portée ; aucune mise à niveau globale ni attestation système dans ce lot. |
| Python `getaddrinfo` et autres avis encore ouverts | Une version corrigée n'implique pas zéro CVE. Les cibles IPv4 sont validées par le projet ; ne pas déclarer un avis résolu sans correctif et vérification de portée. |
| jq CVE-2025-9403 | [Avis encore ouvert, classé non important par Debian](https://security-tracker.debian.org/tracker/CVE-2025-9403), concernant le mode de tests ; ce mode n'est pas utilisé par le moteur. |
| Zeek et Suricata | Absents du banc ; leurs modules et dépendances ne sont pas validés par cette revue. Les autres outils facultatifs ne sont pas exécutés par ces tests. |

La comparaison automatisée avec la base Debian est un inventaire de signaux, pas un total de vulnérabilités exploitables : certains avis restent « ouverts » pour des versions anciennes, certaines lignes concernent plusieurs paquets d'une même source, et Kali peut rétroporter des correctifs. Le rapport du Second Brain conserve les preuves, versions exactes, résultats Linux et limites.

La consultation OSV des gems fournit aussi un exemple de discordance : trois avis `net-imap` ressortent pour 0.4.25, car leurs plages agrégées englobent cette branche. Les avis de l'éditeur [GHSA-46q3-7gv7-qmgg](https://github.com/ruby/net-imap/security/advisories/GHSA-46q3-7gv7-qmgg), [GHSA-8p34-64r3-mwg8](https://github.com/ruby/net-imap/security/advisories/GHSA-8p34-64r3-mwg8) et [GHSA-c4fp-cxrr-mj66](https://github.com/ruby/net-imap/security/advisories/GHSA-c4fp-cxrr-mj66) donnent explicitement **0.4.25 comme corrigée**. Conserver le signal brut et cette qualification, sans changer inutilement de branche ni compter trois failles confirmées ; Audit Suite n'utilise pas IMAP.

## Prochaine revue

Revoir les avis amont avant diffusion et à chaque changement de version. Modifier ensemble les versions, empreintes et seuils, vérifier les dépendances transitives, reconstruire le préfixe puis exécuter le contrôle exact, ShellCheck et toute la suite Linux, y compris WhatWeb réel sur loopback isolé. En cas de régression, sélectionner explicitement un préfixe précédent testé et retirer la nouvelle modification de CI ; ne pas rétrograder silencieusement vers une version connue vulnérable.

## Politique GitHub Actions conservée

| Action | Version lisible | Révision exécutée |
| --- | --- | --- |
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/upload-artifact` | `v7.0.2` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |

Utiliser les dépôts officiels, une révision complète de 40 caractères et un commentaire portant la version vérifiée ; garder les permissions minimales. Ne jamais activer la fusion automatique des mises à jour. Documenter les exceptions avant introduction. Toute mise à niveau reste revue par une personne avant fusion et doit conserver une CI verte sans scan réseau réel.

La configuration Dependabot conserve sa revue hebdomadaire des actions, chaque lundi à 06:00 heure de Paris, cinq PR simultanées au maximum vers `main`, labels `ci` et `technical-debt`. L'activation des alertes et des correctifs automatiques dans les paramètres distants était documentée lors de la revue du 29 juillet ; elle n'a pas été revalidée par cette revue locale. Les propositions automatiques ne remplacent pas la revue.

Avant fusion, lire les notes de version et incompatibilités, vérifier le tag et son SHA auprès du dépôt officiel, puis inspecter le diff (permissions, secrets, entrées et étapes). Pour une version majeure, relire `action.yml`. Exécuter les tests locaux, attendre les contrôles GitHub obligatoires et vérifier que le SHA reste fixé. En cas de régression, rétablir le dernier SHA sain dans une nouvelle PR ; conserver l'historique de l'incident.

## Préparer une compilation déconnectée

L’installateur accepte le chemin absolu d’un répertoire de confiance dans
`AUDIT_SUITE_INPUT_CACHE`. Lorsque cette variable est renseignée, chaque entrée
est copiée en espace temporaire et son SHA-256 est comparé à `etc/toolchain.env`
avant extraction. Une pièce manquante, symbolique ou altérée interrompt
l’installation. Aucun téléchargement de remplacement n’est tenté. Les en-têtes
de compilation restent nécessaires. Le mode hors ligne doit être testé dans
un environnement sans réseau et avec un préfixe privé distinct.

Les noms attendus pour le socle sont `expat.tar.xz`, `python.tar.xz`,
`node.tar.xz`, `jq` et `shellcheck.tar.xz`. Pour le profil complet, les
entrées supplémentaires sont `ruby.tar.xz`, `nmap.tar.bz2`, `public_suffix.gem`,
`addressable.gem` et `whatweb.tar.gz`. Ne pas versionner ce cache ni les
journaux de construction. Après compilation, le [diagnostic](DIAGNOSTIC.md)
contrôle les versions réellement chargées dans l’environnement choisi.

La correspondance avec ces références datées et le contrôle des empreintes
ne constituent pas une nouvelle revue des avis de sécurité des éditeurs.
