# Simulateur de tournées poids lourds

Prototype Streamlit pour préparer et simuler une tournée de livraison en France.
L’application utilise les services publics de la Géoplateforme IGN pour la
recherche d’adresses et le calcul des itinéraires routiers sur la BD TOPO®.

## Lancer l’application

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Une connexion internet est nécessaire. Aucun compte IGN ni clé API n’est
configuré dans ce prototype. Le service d’itinéraire est limité à cinq requêtes
par seconde et les résultats sont mis en cache localement pendant 24 heures.

## Fonctions disponibles

- Modèles de véhicules préremplis (porteur 19 t, porteur 26 t, semi-remorque,
  train routier 44 t), valeurs modifiables, schéma 2D et mode ADR.
- Dépôt et livraisons ajoutés par suggestion d’adresse IGN, clic sur la carte
  ou collage d’une liste d’adresses.
- Carte Plan IGN ou photo aérienne, ordre optimisé, horaires, temps sur place,
  kilomètres cumulés, pause de 45 minutes et retour facultatif au dépôt.
- Feuille de route téléchargeable en CSV et itinéraire téléchargeable en GPX.
- Le schéma de profil du véhicule sélectionné affiche les dimensions et poids
  renseignés; il est indicatif et non à l’échelle.
- Recherche exacte de l’ordre jusqu’à 8 livraisons; au-delà, plus proche voisin
  suivi d’une amélioration 2-opt.

L’exemple initial autour de Lyon peut être remplacé ou modifié.

## Limites du prototype

Le calcul utilise les durées estimées du réseau IGN, pas le trafic en temps
réel. L’API BD TOPO® accepte au plus trois contraintes d’exclusion par requête.
L’application teste plusieurs groupes de contraintes, puis vérifie les
attributs de restriction retournés pour les tronçons choisis. Les restrictions
signalées sont visibles sur la carte et dans la feuille de route. Cette
vérification est indicative : elle ne remplace ni un contrôle réglementaire,
ni la signalisation routière, ni la validation de la faisabilité opérationnelle.

Selon la zone et la disponibilité du moteur pgRouting, la Géoplateforme peut
retourner un itinéraire calculé par un autre moteur. Dans ce cas, les tronçons
concernés sont marqués en orange et l’application indique que le contrôle du
gabarit n’est pas garanti; le calcul routier reste disponible.

Cette version traite une tournée à la fois. La sectorisation Gillet–Miller,
les 24 agences et la simulation en lots de 600/1 200 tournées ne sont pas
encore intégrées.

## Tests

```powershell
python -m pytest
```

## CI/CD

Le workflow [GitHub Actions](.github/workflows/ci.yml) s’exécute sur les
pull requests vers `main`, après chaque push sur `main` et à la demande. Il
installe Python 3.12 et les dépendances, compile les modules Python et lance
les tests.

Le déploiement est assuré par **Streamlit Community Cloud**, qui suit le dépôt
et la branche configurés pour l’application. Après la fusion d’une pull
request dans cette branche, Streamlit détecte le changement et redéploie
l’application. Aucun secret ni jeton de déploiement Streamlit n’est requis
dans GitHub Actions.

Pour empêcher le déploiement d’un changement qui échoue aux tests, configurez
une règle de protection sur `main` dans GitHub : exiger une pull request et le
contrôle de statut **Tests** avant la fusion. L’application Streamlit Cloud
doit pointer vers la même branche `main` et le point d’entrée `app.py`.
Voir la documentation officielle pour [déployer une application](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
et [gérer une application](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app).

## Application en ligne

[Ouvrir l’application Streamlit](https://mta-optim-tournee.streamlit.app/)