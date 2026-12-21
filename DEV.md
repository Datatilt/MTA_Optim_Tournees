# Développement et passage à l’échelle

## 1. Objectif et avis de faisabilité

L’objectif est de programmer les tournées quotidiennes des chauffeurs en
tenant compte du réseau routier accessible à chaque camion, notamment de sa
hauteur, de sa largeur, de sa longueur, de son poids total et de son poids par
essieu. L’irritant métier est que Google Maps ne permet pas, dans le processus
actuel, de garantir un itinéraire compatible avec le gabarit d’un poids lourd.

**Le projet est faisable**, et constitue un bon cas d’école pour comparer des
tournées et mesurer le potentiel d’optimisation. Il faut toutefois distinguer
deux étapes :

1. **Démontrer et mesurer la valeur** sur des tournées existantes, en comparant
   l’ordre Google Maps, l’ordre réellement effectué et un ordre optimisé, à
   arrêts et véhicule identiques.
2. **Mettre en production un routage poids lourd fiable**, après validation des
   données routières, des contraintes et des temps de calcul. Le prototype
   actuel ne garantit pas encore qu’un itinéraire IGN est contrôlé avec toutes
   les restrictions de gabarit : voir la section [Limites connues](#6-limites-connues).

Le périmètre annoncé représente **24 agences, 600 chauffeurs et jusqu’à
1 200 tournées par jour** : une tournée du matin et une tournée de l’après-midi
par chauffeur, en moyenne. Les tournées étant déjà organisées par agence et
par secteur et durant approximativement une journée, il est pertinent de
commencer par optimiser **chaque tournée séparément**, sans modifier
l’affectation des clients aux chauffeurs.

L’économie de gazole est un bénéfice à mesurer, pas une hypothèse à tenir pour
acquise. Une baisse des kilomètres peut produire un gain, mais la consommation
dépend aussi du véhicule, de sa charge, du relief, du trafic, du style de
conduite et des arrêts. Le prototype ne calcule pas directement une économie
en euros.

## 2. Ce qui a été développé

Une première application Streamlit permet de simuler une tournée autour d’un
dépôt et de points de livraison :

- saisir les caractéristiques d’un véhicule, à partir de modèles préremplis
  modifiables ;
- activer une option ADR ;
- ajouter des points à partir de suggestions d’adresses IGN, d’un clic sur la
  carte ou d’une liste d’adresses ;
- régler l’heure de départ, la durée de service à chaque livraison et le retour
  éventuel au dépôt ;
- demander des temps et distances routiers IGN pour les liaisons entre points,
  puis optimiser leur ordre ;
- afficher l’itinéraire sur le Plan IGN, contrôler les restrictions retournées
  par le moteur routier et signaler les tronçons à vérifier ;
- produire une feuille de route avec heures, kilomètres cumulés et pauses, et
  télécharger un CSV ou un GPX.

Les services publics utilisés sont l’autocomplétion d’adresses et le calcul
d’itinéraire de la Géoplateforme IGN. Les durées sont des estimations du réseau
routier, pas des durées tenant compte du trafic en temps réel.

### Organisation du code

| Fichier | Responsabilité | Utilité pour le besoin |
|---|---|---|
| [`app.py`](app.py) | Interface Streamlit, carte, saisie du véhicule et des arrêts, affichage et exports. | Permet à un utilisateur de tester une tournée sans préparer de fichier de données. |
| [`ign_services.py`](ign_services.py) | Appels IGN pour les adresses et les itinéraires, contrôle des réponses, temporisation et cache. | Fournit les coordonnées, distances, durées et géométries nécessaires à la simulation. |
| [`planner.py`](planner.py) | Modèles de véhicules, groupes de contraintes, construction de matrice et examen des restrictions reçues. | Relie les caractéristiques du camion aux calculs de trajet et à la comparaison des arrêts. |
| [`tour.py`](tour.py) | Ordre de passage, calcul du coût d’un ordre et feuille de route avec pause après 4 h 30 de conduite. | Fournit le premier mécanisme d’optimisation à l’échelle d’une seule tournée. |
| [`tests/`](tests) | Tests ciblés sur l’optimisation, la pause, les contraintes et les replis. | Réduit le risque de régression lors de l’intégration des données réelles. |
| [`requirements.txt`](requirements.txt) | Dépendances Python de l’application et des tests. | Permet d’installer et de relancer le prototype. |

### Méthode d’optimisation actuelle

La matrice contient une durée et une distance estimées pour chaque paire de
points. Pour une tournée de huit arrêts ou moins, le programme évalue toutes
les permutations et conserve celle dont le temps de conduite estimé est le
plus court. Au-delà, il utilise une heuristique du plus proche voisin suivie
d’une amélioration 2-opt.

Cette optimisation **réordonne les arrêts d’une tournée donnée**. Elle ne
répartit pas encore les livraisons entre plusieurs véhicules et n’implémente
pas l’heuristique Gillet–Miller. La sectorisation par agence et par secteur
reste un contexte métier à intégrer.

## 3. Jeu de données à demander au client

Les deux fichiers annoncés — **tournée réelle** et **tournée programmée avec
Google Maps** — sont un bon point de départ. Pour les comparer correctement,
il faut pouvoir relier les deux versions à la même tournée, à la même date, au
même véhicule et aux mêmes points de livraison. Un format tabulaire CSV ou
Parquet est adapté ; une ligne par arrêt est généralement plus facile à
valider qu’une cellule contenant une liste d’adresses.

### Champs recommandés

| Groupe | Champs souhaités |
|---|---|
| Identification et organisation | Identifiant pseudonymisé de tournée, date, agence, secteur, équipe ou chauffeur pseudonymisé, service (`matin` / `après-midi`), dépôt. |
| Points de passage | Identifiant d’arrêt, ordre prévu Google, ordre réalisé, adresse, longitude/latitude si disponibles, durée prévue et réelle de service, fenêtre horaire si elle existe. |
| Véhicule | Identifiant ou modèle, hauteur, largeur, longueur, poids total réel chargé, poids par essieu réel ou charge utile si disponible, ADR oui/non. |
| Parcours et résultat | Distance prévue Google, temps prévu, distance réellement parcourue, heures de départ/arrivée, trace GPS horodatée si disponible, consommation de carburant si mesurée. |
| Contexte | Incident ou détour connu, arrêt annulé, changement d’adresse, contraintes d’accès connues, date et source du relevé. |

Les données doivent indiquer les **unités**, le référentiel des coordonnées et
la signification des valeurs manquantes. Les identifiants nominatifs peuvent
être remplacés par des identifiants pseudonymisés. Il est utile de commencer
par un extrait représentatif couvrant les agences, les secteurs, les gabarits
de camions, les deux plages de service et des tournées de tailles différentes.

**Pour chiffrer un gain réel de gazole**, demander si possible les litres
consommés ou les données télématiques correspondantes. Sans mesure de
consommation, on pourra calculer des différences de kilomètres et de temps,
puis produire une estimation de carburant à partir d’hypothèses à valider avec
le client ; cette estimation devra être présentée séparément d’une économie
observée.

## 4. Démarche proposée pour évaluer la faisabilité

### Étape A — Audit et préparation

1. Recevoir un échantillon et documenter le schéma, les unités et les sources.
2. Dédupliquer les tournées et les arrêts ; vérifier qu’un arrêt prévu peut
   être rapproché de l’arrêt réellement effectué.
3. Contrôler les coordonnées, les adresses, les heures, les distances, les
   valeurs de poids et de gabarit, les points manquants et les arrêts annulés.
4. Mesurer le nombre d’arrêts moyen et maximal par tournée : il détermine
   directement la taille des matrices et le choix d’algorithme.
5. Construire un jeu de référence séparé pour éviter d’ajuster la méthode et
   de la mesurer sur les mêmes tournées.

### Étape B — Comparaison sur des arrêts identiques

Pour chaque tournée du jeu de référence, calculer trois scénarios distincts :

1. l’ordre prévu par Google Maps ;
2. l’ordre réellement réalisé, s’il est reconstituable ;
3. l’ordre optimisé par le prototype ou par le service de routage qui aura été
   validé.

Les scénarios doivent utiliser le même dépôt, les mêmes arrêts, le même
véhicule, le même état de retour au dépôt et des hypothèses comparables sur le
temps de service. Comparer les kilomètres, le temps de conduite estimé, la
durée totale, les pauses, les arrêts oubliés et les trajets qui ne sont pas
autorisés pour le véhicule.

Quand une trace GPS existe, elle permet de rapprocher le parcours théorique
des routes empruntées, mais un détour réel n’est pas automatiquement une
erreur : il peut résulter du trafic, d’un chantier ou d’une instruction
opérationnelle.

### Étape C — Valider le routage poids lourd

Comparer les restrictions présentes dans les données routières aux cas
connus du client et à des exemples vérifiés sur le terrain. En priorité,
confirmer la disponibilité et la couverture des restrictions de hauteur et
de poids pour les régions et secteurs concernés. Vérifier également les
restrictions de largeur, longueur, charge par essieu et ADR si elles sont
nécessaires.

Si un service public ne fournit pas des résultats assez homogènes ou complets,
évaluer une solution de routage poids lourd dédiée ou l’hébergement et la
maintenance d’un graphe routier maîtrisé. Le choix dépendra de la couverture,
de l’actualité des restrictions, de la licence, des garanties du fournisseur,
du volume d’appels, du coût et des exigences d’exploitation.

## 5. Passer de 1 tournée à 600 puis 1 200

Le passage à l’échelle devrait se faire en lots contrôlés. Les **600 tournées
du matin** et les **600 tournées de l’après-midi** forment deux lots
identifiables ; ils peuvent ensuite être rassemblés en un bilan quotidien.

### Phase 1 — Une tournée de référence

- Importer une tournée réelle et sa version Google.
- Vérifier manuellement ses arrêts, ses coordonnées et son véhicule.
- Comparer les trois scénarios et expliquer toute différence.
- Enregistrer les résultats et les éventuelles restrictions non vérifiables.

Cette étape confirme que le format des données et les règles de comparaison
sont compris par les équipes métier.

### Phase 2 — Lot pilote, puis 600 tournées

1. Traiter un petit lot représentant les 24 agences, plusieurs secteurs,
   plusieurs gabarits et différents nombres d’arrêts.
2. Corriger les erreurs de données et les règles d’exception avant de
   poursuivre.
3. Exécuter les 600 tournées du matin comme **tournées indépendantes**, avec
   un identifiant de lot, un statut et un résultat par tournée. Une tournée
   non géocodée ou sans trajet doit être signalée et isolée, pas supprimée ni
   remplacée silencieusement.
4. Contrôler des résultats par agence, par secteur, par gabarit et par taille
   de tournée, puis faire valider les anomalies par un exploitant.

### Phase 3 — 1 200 tournées quotidiennes

Une fois le lot du matin stable, appliquer le même pipeline aux 600 tournées
de l’après-midi. Ajouter un identifiant de service pour distinguer matin et
après-midi, et vérifier les liens éventuels entre les deux tournées d’un même
chauffeur : véhicule, dépôt, retour, charge déjà présente et horaires. Ne pas
supposer que les deux tournées sont indépendantes si la seconde dépend de la
première.

### Architecture cible

Pour un essai sur des fichiers, le programme peut charger, contrôler et traiter
un lot sur un poste ou un serveur. Pour une utilisation régulière, il est
préférable de séparer :

- **Import et validation** : lecture du fichier, contrôle de schéma, unités,
  coordonnées et clés de rapprochement ; rapport des lignes rejetées.
- **Stockage des tournées** : conserver les données d’entrée, les versions
  normalisées et les résultats, avec un statut et des horodatages par tournée.
- **Calcul routier** : mise en file des demandes, limitation centralisée du
  débit, cache durable des couples origine-destination et des profils
  véhicules, reprise des erreurs transitoires et journal des réponses.
- **Optimisation** : traiter séparément chaque tournée ou chaque secteur,
  enregistrer l’ordre proposé et les raisons de non-optimisation.
- **Contrôle métier** : mettre en évidence les résultats avec restrictions
  inconnues, gabarit dépassé, adresse incertaine ou gain anormal ; demander
  une validation humaine avant toute diffusion.
- **Restitution** : exporter un bilan global et des feuilles de route par
  tournée, agence et service.

La parallélisation peut accélérer les calculs, mais ne doit pas dépasser le
débit permis par le fournisseur. Les tentatives doivent être idempotentes :
un redémarrage du lot ne doit pas créer des résultats en double. Les erreurs
de réseau ou de limite de débit peuvent être réessayées avec temporisation ;
une absence de route ou une contrainte non prise en charge doit rester une
anomalie explicite.

### Ordre de grandeur des appels routiers

Le prototype construit une matrice dirigée : les distances et temps de `A vers
B` ne sont pas supposés identiques à ceux de `B vers A`. Pour six livraisons,
avec un retour au dépôt et deux groupes de contraintes, cela représente
environ **84 appels de calcul routier par tournée** avant les effets du cache,
des routes introuvables ou des replis. À titre d’ordre de grandeur, cela ferait
jusqu’à **50 400 appels pour 600 tournées** et **100 800 pour 1 200 tournées**
dans cette configuration.

La limite publiée du service IGN est de cinq requêtes par seconde depuis une
même adresse IP, soit un plancher théorique d’environ 2 h 48 pour 50 400
requêtes et 5 h 36 pour 100 800 requêtes, sans compter la latence, les reprises
et les autres utilisateurs du service. Ce calcul est un signal de capacité,
pas une promesse de durée. Le nombre réel d’arrêts, le cache et le moteur de
routage modifieront fortement le résultat. Le mode ADR ou les appels de repli
peuvent augmenter ce volume.

Avant le lot complet, mesurer le nombre moyen d’appels par tournée et le temps
observé sur un lot pilote. Réduire les appels inutiles en réutilisant les
coordonnées géocodées et les matrices déjà calculées, et en regroupant les
travaux par secteur et par profil de véhicule. Si le débit ou les garanties de
l’API publique ne conviennent pas, évaluer une offre adaptée au volume ou un
moteur routier hébergé par l’entreprise.

## 6. Limites connues

- L’application actuelle traite une tournée à la fois ; elle ne charge pas
  encore le fichier client ni les 24 agences.
- L’ajout d’une liste d’adresses prend actuellement la première suggestion
  renvoyée par le géocodeur. Un import industrialisé devra conserver les
  ambiguïtés et demander une correction ou une validation plutôt que supposer
  que chaque correspondance est certaine.
- L’heuristique Gillet–Miller et l’affectation de livraisons entre véhicules
  ne sont pas implémentées. L’optimisation actuelle change seulement l’ordre
  des arrêts d’une tournée.
- L’API IGN accepte un nombre limité de contraintes d’exclusion par requête.
  La disponibilité et la couverture du moteur pgRouting peuvent varier selon
  les coordonnées ; il peut répondre sans route ou ne pas accepter les
  contraintes demandées.
- Le prototype peut alors utiliser un moteur routier de repli. Dans ce cas,
  les attributs ou contraintes poids lourd ne sont pas garantis. L’application
  doit afficher un contrôle incomplet, et un tel itinéraire ne doit pas être
  présenté comme sûr ou conforme.
- Les restrictions absentes ou inconnues dans la base ne prouvent pas qu’une
  route est franchissable. Le contrôle cartographique ne remplace ni les
  panneaux, ni les arrêtés locaux, ni une validation réglementaire et
  opérationnelle.
- Les poids par essieu doivent refléter le véhicule **dans son état de
  chargement**. Une seule limite de poids par essieu ne suffit pas toujours :
  il faut connaître la configuration du véhicule et la répartition des charges
  pour calculer les charges réelles.
- Les horaires et pauses sont indicatifs. Le prototype ajoute une pause après
  4 h 30 de conduite, mais ne modélise pas encore toutes les règles de temps de
  travail, les fenêtres de livraison, le trafic, les pauses déjà effectuées
  ni les conditions de quai.
- Les valeurs des modèles de véhicules sont des valeurs de démonstration ; le
  parc réel doit être fourni et validé par le client.

## 7. Critères de décision

La faisabilité fonctionnelle est favorable : les tournées existantes peuvent
être utilisées pour mesurer une optimisation d’ordre et comparer les
kilomètres estimés à ceux de Google Maps et du réel. La faisabilité d’un
routage poids lourd **fiable à l’échelle quotidienne** reste à confirmer par
un test de couverture sur le jeu représentatif et par une décision sur le
fournisseur routier.

À la fin du pilote, recommander le passage au lot de 600 si :

- les arrêts sont rapprochés de manière fiable entre les fichiers ;
- les données véhicule et chargement sont suffisamment complètes ;
- les itinéraires calculés et les restrictions sont vérifiés sur les cas
  représentatifs ;
- les résultats sont exploitables par les équipes, y compris les exceptions ;
- le temps et le coût de calcul mesurés sont compatibles avec l’exploitation ;
- les gains estimés sont validés sur un échantillon sans présenter les
  estimations de carburant comme des économies réellement mesurées.

Le passage de 600 à 1 200 consiste ensuite à industrialiser le même pipeline,
à traiter explicitement les services matin et après-midi, à absorber les
exceptions et à surveiller le temps d’exécution. Il ne nécessite pas, à lui
seul, de changer l’algorithme ; une optimisation globale de l’affectation des
clients ou des véhicules constituerait un chantier distinct.

## Références techniques

- [Calcul d’itinéraire de la Géoplateforme IGN](https://ignf.github.io/cartes.gouv.fr-documentation/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/calcul-itineraire/)
- [Autocomplétion d’adresses de la Géoplateforme IGN](https://ignf.github.io/cartes.gouv.fr-documentation/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/autocompletion/)
- [Lancement du prototype](README.md#lancer-lapplication)
