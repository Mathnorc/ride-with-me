# Ride With Me – Réseau social pour cyclistes

Ce dépôt contient le code d'une application Web simple pensée pour servir de base
à un réseau social dédié aux cyclistes. L'objectif est de permettre aux
utilisateurs de proposer des entraînements, de s'y inscrire (dans la limite
des places disponibles), de rechercher des événements par ville, de suivre
d'autres membres et de partager des activités importées depuis des services
tiers comme Strava ou Garmin.

L'application est développée avec **FastAPI** et **Starlette** (inclus
automatiquement avec FastAPI) et utilise la librairie **Jinja2** pour le
rendu de modèles HTML. Une base de données SQLite est employée pour
persister les informations côté serveur.

> **Remarque :** l'environnement fourni ne dispose pas d'accès Internet pour
> installer des bibliothèques supplémentaires comme Django ou Flask. FastAPI
> et Jinja2 sont déjà installés, ce qui permet de construire une application
> Web complète sans dépendances externes.

## Fonctionnalités principales

- **Inscription et connexion des utilisateurs** : le module de session de
  Starlette permet de mémoriser l'identité du visiteur via un cookie signé.
- **Pages de profil** : chaque membre dispose d'une page publique listant
  ses entraînements publiés, ses abonnements et les activités importées.
- **Suivi (abonnement) entre membres** : il est possible de s'abonner à un
  autre utilisateur pour suivre ses activités.
- **Gestion des entraînements** : un utilisateur peut créer un entraînement
  en précisant le lieu, la date, l'heure, la distance, la difficulté et le
  nombre maximum de participants. Les autres utilisateurs peuvent s'y
  inscrire tant que la limite n'est pas atteinte.
- **Recherche par ville** : filtre les entraînements par ville (nom de la
  commune) via un paramètre de requête dans l'URL.
- **Import d'activités** : permet d'ajouter manuellement des activités
  réalisées (une intégration complète avec Strava ou Garmin nécessiterait
  l'enregistrement d'une application et des identifiants tiers, voir
  ci‑dessous).

- **Commentaires et notifications** : les membres peuvent commenter les
  entraînements proposés par d'autres utilisateurs. Des notifications sont
  générées lorsque quelqu'un s'abonne à votre profil ou rejoint/commentaire
  un de vos entraînements. La page « Notifications » liste tous les
  événements récents.
- **Connexion à Strava ou Garmin** : sur la page d'import d'activité, des
  boutons permettent de lancer la connexion à votre compte Strava ou Garmin.
  Ces liens sont actuellement des placeholders – l'intégration OAuth reste
  à mettre en œuvre (voir la section « Intégration avec Strava et Garmin »).

## Structure du projet

```
ride_with_me/
├── main.py           # Point d'entrée de l'application FastAPI
├── database.py       # Fonctions utilitaires pour la base de données SQLite
├── templates/        # Modèles HTML Jinja2
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── propose_training.html
│   ├── training_detail.html
│   ├── profile.html
│   ├── search.html
│   ├── import_activity.html
│   └── notifications.html
└── static/
    └── styles.css    # Feuille de style simple
```

## Installation et exécution

1. Naviguez dans le dossier `ride_with_me` :

```bash
cd ride_with_me
```

2. Exécutez le serveur :

```bash
uvicorn main:app --reload --port 8000
```

L'option `--reload` permet de recharger le serveur automatiquement lors de
changements dans le code. Ouvrez ensuite votre navigateur à l'adresse
`http://localhost:8000`.

## Intégration avec Strava et Garmin

La plateforme Strava propose une API riche pour accéder aux activités des
utilisateurs. Selon la documentation officielle :

* « Toutes les requêtes à l'API Strava nécessitent une authentification »【666381546124873†L105-L112】. La création d'une application et l'obtention d'un token d'accès sont indispensables.
* Le *Swagger playground* permet de tester les appels d'API et d'observer les réponses avant d'écrire du code client【666381546124873†L116-L124】.

La plateforme Garmin offre également une API via son programme développeur. Le
module *Activity API* fournit un accès aux données détaillées capturées
pendant une activité sportive. Les fonctionnalités clés incluent une
architecture REST et la possibilité de choisir entre un modèle *push* ou
*pull* pour recevoir les données【107674786574105†L34-L58】. L'accès au
programme est gratuit pour les développeurs approuvés【107674786574105†L17-L21】.

Pour mettre en œuvre une véritable synchronisation, il vous faudra :

1. Créer un compte développeur sur les plateformes Strava et Garmin.
2. Enregistrer votre application pour obtenir les clés `client_id` et
   `client_secret`.
3. Implémenter le flux OAuth 2.0 pour permettre aux utilisateurs de
   connecter leurs comptes et autoriser l'accès à leurs données.
4. Stocker le `access_token` retourné par l'API et l'utiliser pour
   récupérer périodiquement les activités.

Dans cette démonstration, l'import d'activités est simplifié via un
formulaire manuel. Des exemples de code illustrant la connexion à Strava
seraient ajoutés dans un environnement ayant accès à Internet et aux
bibliothèques nécessaires.
