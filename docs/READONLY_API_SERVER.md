# API locale en lecture seule

`api/server.py` expose les sorties JSON locales et la page web locale via HTTP.

## Lancement

```bash
python3 api/server.py --host 127.0.0.1 --port 8765
```

Par défaut, l'écoute est limitée à `127.0.0.1`.

`--host` accepte uniquement une adresse IP loopback littérale :

```text
127.0.0.0/8
::1
```

Exemple IPv6 :

```bash
python3 api/server.py --host ::1 --port 8765
```

Les adresses non loopback (`0.0.0.0`, une adresse LAN ou une adresse publique)
et les noms d'hôte sont refusés avant la création du serveur. Il n'existe aucun
mode de contournement pour une écoute distante : cette capacité nécessiterait
une revue dédiée et un mécanisme d'authentification.

## Budgets des sous-processus

Chaque route dynamique possède un délai maximal :

| Route | Délai par défaut |
| --- | ---: |
| `/api/status` | 10 s |
| `/api/modules` | 10 s |
| `/api/history` | 10 s |
| `/api/history/paths` | 10 s |
| `/api/latest` | 10 s |
| `/api/run` | 10 s |
| `/api/report` | 10 s |
| `/api/plan` | 10 s |
| `/api/snapshot` | 15 s |

La sortie combinée `stdout` + `stderr` est limitée à 1 048 576 octets par
commande. Les valeurs peuvent être remplacées au lancement :

```bash
python3 api/server.py \
  --host 127.0.0.1 \
  --port 8765 \
  --command-timeout 20 \
  --max-output-bytes 2097152
```

`--command-timeout` remplace tous les délais de route. Les deux valeurs doivent
être strictement positives. Une expiration retourne HTTP `504` avec
`error: command_timeout`; un dépassement de volume retourne HTTP `502` avec
`error: output_limit_exceeded`. Le processus est interrompu et aucune trace
Python n'est incluse dans la réponse.

`/api/routes` publie le délai effectivement appliqué à chaque route dynamique,
la surcharge éventuelle et la limite de sortie. La spécification OpenAPI
documente les réponses `502` et `504`.

## Routes disponibles

Les [catalogues](ROUTES_JSON.md) de `GET /api/routes` et
`bash bin/routes_json.sh` sont générés depuis [OpenAPI](OPENAPI.md). Ils
couvrent uniquement les chemins de l’API. Toutes les opérations utilisent GET.

| Chemin | Usage |
| --- | --- |
| `/api/health` | Réponse du serveur, version et commit |
| `/api/status` | [État des prérequis](STATUS_JSON.md) et compteurs locaux |
| `/api/modules` | Catalogue et conditions de sélection |
| `/api/history` | [Page de résumés](HISTORY_JSON.md), paramètres `limit` et `cursor` |
| `/api/history/paths` | Emplacements de l’index et du cache |
| `/api/latest` | Dernier détail en cache, lu à la demande |
| `/api/run` | Détail vérifié ou résumé de secours pour `run_id` |
| `/api/report` | Rapport HTML vérifié pour `run_id` et `kind` parmi `private`, `shareable` et `technical` |
| `/api/snapshot` | [Instantané](API_SNAPSHOT_JSON.md) avec disponibilités par composant |
| `/api/plan` | Aperçu uniquement |
| `/api/routes` | Catalogue et limites effectives |
| `/api/openapi.json` | Contrat public |

Un paramètre inconnu, répété ou explicitement vide produit HTTP 400. Omettre
les paramètres facultatifs pour conserver leurs valeurs par défaut.

## Préparer un aperçu

`GET /api/plan?targets=127.0.0.1&profile=fast&categories=all` appelle
`bin/plan_json.sh` sans lancer de module ni créer de dossier d’audit.

| Paramètre | Valeurs |
| --- | --- |
| `targets` | Cible ou liste séparée par des virgules, obligatoire |
| `profile` | `fast` par défaut, `full` ou `stealth` |
| `categories` | Sélection explicite de modules ou `all`, valeur par défaut de la route |
| `run_id` | [Identifiant facultatif](HISTORY_JSON.md) de 1 à 128 caractères |
| `allow_public`, `no_udp`, `no_zeek`, `no_suricata` | Faux par défaut. Vrai avec `1`, `true`, `yes` ou `on`. Faux avec `0`, `false`, `no` ou `off`. |

## Spécification

`/api/openapi.json` sert le fichier `api/openapi.json` après injection de la
version canonique et du commit courant. `/api/health` expose les mêmes valeurs.

## Comportement

- `/` et `/index.html` servent `web/index.html`.
- Les routes `/api/*` retournent du JSON, sauf le rapport HTML de `/api/report`.
- Les méthodes non prévues sont refusées.
- Les chemins inconnus retournent une erreur JSON.
- Les réponses utilisent `Cache-Control: no-store`.
- Les routes dynamiques bornent leur durée et le volume capturé de leurs
  sous-processus.
- Les erreurs HTTP des sous-processus n'exposent ni la commande exécutée, ni
  `stderr`, ni les chemins internes des ressources statiques.
- Les journaux HTTP omettent les URL et les paramètres. Les erreurs des
  sous-processus conservent le type de défaillance et les codes utiles au
  diagnostic, sans ligne de commande ni sortie brute. Les requêtes GET restent
  visibles dans les outils locaux du navigateur. Les journaux du moteur et les
  archives de résultats restent privés.

## Lecture des manifests et rapports sous Linux

Les détails de run et les rapports passent par une ouverture sécurisée par
descripteurs. Chaque composant du chemin est ouvert sans suivre les liens
symboliques. Le fichier final est d'abord épinglé avec `O_PATH`, puis son
type est contrôlé avant toute ouverture pour lecture : FIFO, sockets,
répertoires et périphériques sont refusés. Le lecteur rouvre cet inode par
`/proc/self/fd`, avec `O_NONBLOCK`, contrôle sa taille, borne les lectures et
vérifie son identité et ses métadonnées avant et après lecture. Les
descripteurs sont fermés sur les chemins de succès comme d'erreur.

Cette protection requiert Linux et un `/proc/self/fd` accessible. Sans ces
mécanismes, la lecture de manifest/rapport échoue explicitement ; aucune
lecture de secours par chemin n'est tentée. Cela restreint ces fonctionnalités
sur Windows et sur les systèmes sans `O_PATH`. Les autres routes conservent
leur fonctionnement existant. Les installations dont `output` ou un de ses
parents est un lien symbolique doivent utiliser un chemin physique.

Les limites restent 1 Mio par manifest et 32 Mio par rapport. Cette protection
évite l'attente d'un partenaire FIFO ; elle ne constitue pas un délai maximal
pour les entrées/sorties d'un système de fichiers défaillant. Elle ne couvre
pas les autres lecteurs CLI Bash ni les écritures de fichiers. Les répertoires
du projet doivent rester contrôlés par l'utilisateur de confiance.
