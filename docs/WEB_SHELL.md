# Tableau de bord local

Depuis la racine du dossier, sous Linux avec les [prérequis vérifiés](DEPENDENCY_MAINTENANCE.md),
lancez `python3 api/server.py --host 127.0.0.1 --port 8765`. Ouvrez
[l’accueil](http://127.0.0.1:8765/). Le serveur expose les résultats locaux.
Gardez-le sur la boucle locale et arrêtez-le avec Ctrl+C à la fin.

## Parcours

1. **Accueil** propose un exemple fictif accessible sans adresse ni demande de détail. Après un audit, le dernier bilan est proposé en premier.
2. **Installation** sépare le socle, les commandes des six contrôles et les droits. Le diagnostic de présence laisse le contrôle des versions au terminal.
3. **Préparer** demande des cibles et une sélection explicite. Le plan ne lance rien. L’aperçu passe par une requête locale GET dont l’URL contient les cibles. Ne copiez pas cette URL dans une discussion ni dans un ticket.
4. **Résultats** charge les résumés par pages de 50 puis lit le détail à la demande. Les compteurs et les motifs de couverture restent distincts des constats. Si une fiche est absente, utilisez le résumé avec prudence.
5. Pour lire un rapport, ouvrez la prévisualisation des données sensibles puis confirmez sa lecture. Relisez le document complet, y compris les pièces, les textes et l’impression. Une copie plus ancienne nécessite une nouvelle génération. Conservez l’archive privée sur place.

Le contrat et les erreurs sont décrits dans [l’API locale](READONLY_API_SERVER.md).
Les dossiers `web/` et `api/` doivent provenir de la même version. Le tableau
de bord utilise des fichiers statiques locaux, sans dépendance d’exécution externe.

## Recette reproductible

Le test de rendu sûr fait partie de `bash bin/test_all.sh`. Le parcours visuel
facultatif exige Node.js, Playwright et un navigateur Chrome déjà installés.
Lancez `node tests/browser/dashboard.cjs`. Les réponses HTTP du test sont
entièrement simulées. La variable `AUDIT_SUITE_SCREENSHOTS` peut désigner
un dossier privé hors dépôt pour les captures. La mesure de sélection borne
la prise en compte locale du clic et le calcul de mise en page, hors réponse
du serveur. Voir aussi la [recette des rapports](HTML_REPORT.md).

## Recette humaine à réaliser

Faire essayer le parcours à cinq personnes, individuellement, avec des données
fictives. Pour chaque tâche, relever réussite autonome, temps, aide demandée et
erreur de compréhension. Ne conserver aucune identité. Demander à chaque personne
de retrouver l’exemple, d’expliquer un contrôle ignoré, de préparer deux cibles
fictives sans élargir le choix, de distinguer un détail absent d’un vrai zéro
et de désigner le fichier à relire avant partage.

Compléter au clavier seul puis sous Firefox avec NVDA. Vérifier les noms de
commandes, l’annonce brève du résultat, le focus après trois sélections et
le retour au formulaire en erreur. Vérifier le zoom natif à 200 % et 400 %.
Toute confusion entre aperçu et exécution, archive privée et copie filtrée
ou couverture partielle et bilan complet impose un nouvel essai après correction.
