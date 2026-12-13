# Sécurité et périmètre d'utilisation

Pour signaler une vulnérabilité, suivre la politique privée décrite dans
[`../SECURITY.md`](../SECURITY.md). Ne pas publier de preuve d’exploitation,
de secret ou de résultat d’audit dans une issue.

AUDIT-SUITE est un outil d'audit réseau défensif.

Il doit être utilisé uniquement dans un cadre autorisé :

- réseau personnel ;
- lab local ;
- CTF / HTB ;
- environnement client avec autorisation explicite.

## Règle par défaut

Depuis la version 0.2.0, les cibles publiques sont bloquées par défaut.

Le launcher accepte uniquement les formats suivants :

- IPv4 simple : `192.168.1.10`
- CIDR IPv4 : `192.168.1.0/24`
- plusieurs cibles séparées par virgules ou espaces : `192.168.1.0/24,10.10.10.5`

## Plages autorisées par défaut

Les plages suivantes sont autorisées sans option spéciale :

- `10.0.0.0/8`
- `172.16.0.0/12`
- `192.168.0.0/16`
- `127.0.0.0/8`
- `169.254.0.0/16`
- `100.64.0.0/10`

Toute autre cible est refusée par défaut.

## Option `--allow-public`

L’exception concerne uniquement des périmètres explicitement autorisés. Elle ne confirme jamais le lancement.

AUDIT-SUITE ne doit pas être lancé sur un périmètre qui ne t'appartient pas ou qui n'a pas été clairement autorisé.

## Exemples acceptés par défaut

```text
192.168.1.0/24
192.168.1.10
10.10.10.5
172.16.0.0/16
```

## Exemples refusés par défaut

```text
8.8.8.8
1.1.1.1
example.com
https://example.com
203.0.113.0/24
```

## État du hardening 0.2.0

Déjà traité dans la branche `feat/v0.2-hardening-bash` :

- validation stricte IPv4/CIDR côté launcher ;
- blocage des cibles publiques par défaut ;
- option explicite `--allow-public` ;
- correction de `MOD_REQUIRES` ;
- lecture des métadonnées module dans un shell enfant ;
- exécution des modules dans un shell enfant ;
- passage des cibles aux modules via tableaux Bash ;
- génération du manifest avec `jq` ;
- résultats modules ajoutés au manifest : statut, code retour, durée et dossier de sortie ;
- ajout de ShellCheck en CI ;
- ajout de tests Bash pour `core/lib_validate.sh` ;
- suppression de l'installation automatique des dépendances par défaut.

## Prochains contrôles

- traiter les sorties d’audit suivies dans Git ;
- maintenir le test de non-blocage du logging sur POSIX ;
- rendre les statuts modules fidèles aux codes retour ;
- limiter l’API à loopback et borner ses sous-processus ;
- tester un run réel sur lab local après correction ;
- vérifier les archives avant partage.

## Données d’audit

Les fichiers de `output/`, `logs/` et `history/` peuvent révéler :

- topologie et adressage ;
- noms d’hôtes et fabricants ;
- ports et versions de services ;
- vulnérabilités potentielles ;
- chemins et informations sur la machine d’analyse.

Ils doivent rester locaux, être anonymisés avant partage et ne jamais être
committés. Le `.gitignore` ne retire pas un fichier déjà suivi de l’historique.

## Dashboard local

Le serveur refuse toute écoute hors loopback. Son interface sépare HTML, CSS
et JavaScript afin d'appliquer une politique CSP stricte sans
`unsafe-inline`. Les données issues des routes JSON sont rendues avec
`textContent` et des nœuds texte ; elles ne sont jamais interpolées dans une
chaîne HTML.

Les réponses ajoutent également `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` et
`Cross-Origin-Resource-Policy: same-origin`. Ces protections complètent le
caractère local et en lecture seule de l'API ; elles ne remplacent pas la
validation des données ni l'autorisation explicite d'un audit.

## Destinations réseau et redirections

Les six modules réseau revalident IPv4/CIDR juste avant les appels Nmap.
Les cibles multilignes, noms DNS, URL, options et préfixes avec zéro initial
sont refusés. Nmap reçoit les cibles normalisées en tableau et l'option
`-n` désactive sa résolution DNS inverse.

Le module HTTP considère la sortie Nmap comme une donnée non fiable. Chaque
adresse doit être une IPv4 canonique appartenant à au moins une cible explicite.
`--allow-public` permet de déclarer une cible publique ; il n'autorise
aucune autre adresse découverte. Une adresse invalide ou hors périmètre annule
tout le lot avant WhatWeb. Une erreur Nmap empêche également son lancement.

Seuls les ports TCP 80 et 443 à l'état exactement `open` deviennent des URL
`http://IP:80/` et `https://IP:443/`. Les doublons sont supprimés.
Sans service ouvert, WhatWeb n'est pas appelé. Le fichier
`http_targets.txt` est une trace ; WhatWeb lit l'instantané validé en mémoire
par son entrée standard, sans rouvrir ce fichier.

WhatWeb reste au niveau d'agressivité 1 et reçoit systématiquement
`--follow-redirect=never --max-redirects=0`.
Toutes les redirections sont désactivées, même internes au périmètre :
redirections HTTP et rafraîchissements HTML. Un site qui impose une redirection
peut donc être moins bien identifié. Les noms virtuels/SNI personnalisés ne
sont pas pris en charge ; seuls HTTP/80 et HTTPS/443 sont sondés ici.

Ces contrôles protègent les destinations fournies par AUDIT-SUITE et la politique
de redirection WhatWeb. Ils ne sont pas un pare-feu de sortie pour les processus :
les outils installés, leurs plugins et les scripts NSE restent du code de
confiance. La catégorie NSE `vuln` n'est pas réauditée par cette correction.
Pour imposer le périmètre à tous leurs paquets, utiliser un laboratoire avec
filtrage réseau adapté. Ne pas interpréter ce contrôle comme une isolation
contre un opérateur local capable de modifier le code ou les exécutables.

Tests : `python3 tests/test_network_scope.py` utilise des scanners simulés.
Si WhatWeb est installé, le dernier test exécute aussi le vrai binaire contre
deux serveurs loopback, avec ports éphémères, pour les réponses HTTP
301/302/303/307/308 et meta refresh. Il ne contacte aucune adresse extérieure.
Sans ce binaire, ce seul test est explicitement ignoré ; la validation de
livraison doit le faire tourner dans une sandbox Linux avec WhatWeb installé.

Référence : [options officielles WhatWeb](https://github.com/urbanadventurer/WhatWeb/blob/master/whatweb).
