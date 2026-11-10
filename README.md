# RT0705 – Vidéothèque : site web

Tiers présentation de l'application de gestion de vidéothèque (projet RT0705).
Site en Python / Flask avec des gabarits Jinja. Il n'accède jamais à la base :
chaque page appelle l'API REST (dépôt `RT0705-videotheque-api`) et échange
avec elle **en JSON**.

## Lancement

L'application complète (site, API, base) se lance depuis le dépôt de l'API,
les trois dépôts étant clonés côte à côte :

```bash
docker compose up -d --build
```

Le site est alors sur <http://localhost:8080>
(compte de démonstration : `demo@videotheque.local` / `videotheque`).

## Pages

| URL | Rôle |
|---|---|
| `/` | accueil : chiffres clés, derniers ajouts, recherche |
| `/films` | liste avec recherche, filtres, tri et pagination |
| `/films/<id>` | fiche d'un film et historique de ses prêts |
| `/films/nouveau`, `/films/<id>/modifier` | formulaires d'ajout et de modification |
| `/films/<id>/preter` | formulaire de prêt |
| `/prets` | prêts en cours ou historique complet |
| `/genres` | liste, ajout et suppression des genres |
| `/connexion`, `/inscription` | accès au compte |

Le détail des opérations et des appels à l'API de chaque page est dans le
dossier de conception du dépôt de l'API (`docs/conception.md`, § 2.3).

## Organisation du code

| Fichier | Contenu |
|---|---|
| `app/__init__.py` | routes, session, protection CSRF, gestion des erreurs |
| `app/api.py` | client JSON de l'API (transmet le jeton de l'utilisateur) |
| `app/templates/` | gabarits Jinja |
| `app/static/style.css` | feuille de style (thèmes clair et sombre) |

## Configuration

| Variable | Rôle |
|---|---|
| `API_URL` | adresse de l'API (`http://api:5000/api/v1` dans Docker) |
| `SECRET_KEY` | clé de signature du cookie de session |
| `FLASK_DEBUG` | `1` : mode développement avec rechargement à chaud |
