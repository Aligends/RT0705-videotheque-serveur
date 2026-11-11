# RT0705 – Vidéothèque : site web

Tiers présentation de l'application de gestion de vidéothèque (projet RT0705).
Site en Python / Flask avec des gabarits Jinja. Il n'accède jamais à la base :
chaque page appelle l'API REST (dépôt `RT0705-videotheque-api`) et échange
avec elle **en JSON**.

## Lancement

L'application complète (site, API, base) se lance depuis le dépôt de l'API,
les trois dépôts étant clonés côte à côte :

```bash
scripts/init-env.sh
```

```bash
docker compose up -d --build
```

Le site est alors sur <http://localhost:8080>. L'adresse et le mot de passe de
l'administrateur sont affichés par `scripts/init-env.sh`.

## Pages

| URL | Accès | Rôle |
|---|---|---|
| `/` | tous | accueil : chiffres clés, derniers ajouts, films les mieux notés |
| `/films` | tous | liste avec recherche, filtres, tri et pagination |
| `/films/<id>` | tous | fiche du film, avis ; emplacement et prêts pour les utilisateurs connectés |
| `/genres` | tous | liste des genres ; ajout (membre), suppression (administrateur) |
| `/connexion`, `/inscription` | tous | accès au compte |
| `/films/nouveau`, `/films/<id>/modifier` | membre | ajout ; modification par l'auteur du film ou un administrateur |
| `/films/<id>/preter`, `/prets` | membre | prêt d'un film, prêts en cours, historique |
| `/compte` | membre | nom affiché, mot de passe |
| `/export` | membre | téléchargement du catalogue en JSON |
| `/admin/utilisateurs` | administrateur | activation, rôle et suppression des comptes |
| `/admin/journal` | administrateur | journal d'audit |
| `/admin/import` | administrateur | import d'un catalogue JSON |
| `/tp/…` | développement | pages de test du conteneur demandées par le sujet |

Le site masque les boutons et les pages auxquels l'utilisateur n'a pas droit,
mais c'est l'API qui vérifie réellement les droits à chaque appel.

## Sécurité

| Sujet | Mesure |
|---|---|
| Scripts | politique de sécurité du contenu stricte : aucun script ni style écrit dans les pages, un seul fichier `app.js` |
| Affichage | tout contenu saisi est échappé par Jinja ; la page ne peut pas être affichée dans un cadre d'un autre site |
| Formulaires | jeton CSRF sur tous les envois ; cookie de session `HttpOnly`, `SameSite=Lax`, et `Secure` en HTTPS |
| Session | cookie signé par une clé obligatoire d'au moins 32 caractères ; la déconnexion révoque le jeton auprès de l'API |
| Connexion | 20 envois au plus par adresse IP en 5 minutes sur la connexion, l'inscription et le changement de mot de passe |
| Redirections | la page de retour après connexion doit être un chemin interne au site |
| Import | fichier lu en mémoire, 512 Ko au plus, jamais écrit sur disque |
| Conteneur | gunicorn, utilisateur non root, système de fichiers en lecture seule, débogueur réservé au mode développement |

## Pages de test du TP

Le sujet demande de tester le conteneur Flask avec trois pages. Elles sont
servies sous `/tp` quand `PAGES_TP=1` (mode développement de `docker compose`) :

| URL | Ce qu'elle montre |
|---|---|
| `/tp/` | une page HTML simple |
| `/tp/formulaire` | un formulaire, traité par `/tp/traitement` en Python puis affiché par Jinja |
| `/tp/videotheque` | un gabarit Jinja alimenté par le fichier `app/donnees/videotheque.json` |

## Tests

Les tests remplacent l'API par une fausse API en mémoire : ils ne demandent
ni base ni réseau.

```bash
pip install -r requirements-dev.txt
```

```bash
python -m pytest
```

## Organisation du code

| Fichier | Contenu |
|---|---|
| `app/__init__.py` | création de l'application, configuration, filtres d'affichage, pages d'erreur |
| `app/securite.py` | CSRF, en-têtes HTTP, limitation des essais, redirections sûres, contrôle d'accès |
| `app/api.py` | client JSON de l'API (transmet le jeton de l'utilisateur) |
| `app/catalogue.py` | accueil, films, avis, genres, export |
| `app/prets.py`, `compte.py`, `admin.py` | prêts, compte, administration |
| `app/tp.py`, `app/donnees/` | pages de test du TP et leur fichier JSON |
| `app/templates/`, `app/static/` | gabarits Jinja, feuille de style, script |
| `Dockerfile`, `gunicorn.conf.py` | image du site |
| `tests/` | tests automatiques |

## Configuration

| Variable | Rôle |
|---|---|
| `API_URL` | adresse de l'API (`http://api:5000/api/v1` dans Docker) |
| `SECRET_KEY` | clé de signature du cookie de session (32 caractères au minimum) |
| `COOKIES_SECURISES` | `1` : cookie de session envoyé en HTTPS uniquement |
| `NB_PROXYS` | nombre de proxys inverses devant le site (`1` en mode HTTPS) |
| `ESSAIS_AUTH_MAX`, `ESSAIS_AUTH_FENETRE_S` | limite d'envois par adresse IP (20 en 300 secondes) |
| `FUSEAU_HORAIRE` | fuseau d'affichage des dates (`Europe/Paris`) |
| `PAGES_TP` | `1` : active les pages de test `/tp` |
