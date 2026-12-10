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

Ce dépôt ne contient que le code du site. Le conteneur `web` instancie l'image
Flask commune aux deux serveurs, décrite par le `Dockerfile` du dépôt de l'API
(Python 3, Flask, gunicorn, arborescence d'une application Flask) ; il reçoit le
dossier `app/` de ce dépôt par un volume partagé avec l'hôte, en lecture seule.
L'image installe les dépendances listées dans `requirements.txt`.

## Pages

| URL | Accès | Rôle |
|---|---|---|
| `/` | tous | accueil : film du jour, recherche, derniers ajouts, films les mieux notés, chiffres clés |
| `/films` | tous | liste avec recherche, filtres, tri et pagination |
| `/films/hasard` | tous | ouvre la fiche d'un film tiré au sort |
| `/films/<id>` | tous | fiche du film, liens externes (bande-annonce, Wikipédia), avis ; emplacement et prêts pour les utilisateurs connectés |
| `/genres` | tous | liste des genres ; ajout (membre), suppression (administrateur) |
| `/connexion`, `/inscription` | tous | accès au compte |
| `/films/nouveau`, `/films/<id>/modifier` | membre | ajout ; modification par l'auteur du film ou un administrateur |
| `/films/<id>/preter`, `/prets` | membre | prêt d'un film, prêts en cours, historique |
| `/compte` | membre | nom affiché, mot de passe |
| `/export` | membre | téléchargement du catalogue en JSON |
| `/admin/utilisateurs` | administrateur | activation, rôle et suppression des comptes |
| `/admin/journal` | administrateur | journal d'audit |
| `/admin/import` | administrateur | import d'un catalogue JSON |
| `/tp/…` | tous, en mode TP et en développement | pages de test du conteneur demandées par le sujet |

Le site masque les boutons et les pages auxquels l'utilisateur n'a pas droit,
mais c'est l'API qui vérifie réellement les droits à chaque appel.

## Sécurité

| Sujet | Mesure |
|---|---|
| Scripts | politique de sécurité du contenu stricte : aucun script ni style écrit dans les pages, un seul fichier `app.js` |
| Affichage | tout contenu saisi est échappé par Jinja ; la page ne peut pas être affichée dans un cadre d'un autre site |
| Liens externes | écrits seulement s'ils commencent par `https://` (jamais `javascript:`), ouverts dans un nouvel onglet avec `rel="noopener noreferrer"` |
| Formulaires | jeton CSRF sur tous les envois ; cookie de session `HttpOnly`, `SameSite=Lax`, et `Secure` en HTTPS |
| Session | cookie signé par une clé obligatoire d'au moins 32 caractères ; la déconnexion révoque le jeton auprès de l'API |
| Connexion | 20 envois au plus par adresse IP en 5 minutes sur la connexion, l'inscription et le changement de mot de passe |
| Mots de passe | la règle de l'API (10 caractères, dont un chiffre et un caractère spécial) est rappelée sous le champ et vérifiée par le navigateur avant l'envoi (attribut `pattern`) ; l'API reste seule juge et son refus s'affiche sous le champ |
| Redirections | la page de retour après connexion doit être un chemin interne au site |
| Import | fichier lu en mémoire, 512 Ko au plus, jamais écrit sur disque |
| Conteneur | gunicorn (un processus, 8 fils), utilisateur non root, système de fichiers en lecture seule, code monté en lecture seule, débogueur réservé au mode développement |

## Thème

Thème « Trame », inspiré des affiches imprimées en trame (halftone) et du
graphisme asiatique : noir d'encre, rose fluo et jaune acide, étincelles, grands
mots coréens détourés, petits titres en capitales. Le principe est la sobriété :
l'affiche du film porte la couleur, l'interface reste en noir et blanc, et chaque
page montre l'essentiel (les répartitions détaillées de l'accueil sont repliées).

La trame est calculée par le navigateur, en CSS pur : l'image passe en niveaux
de gris, une grille de dégradés circulaires lui est superposée, puis un filtre
de contraste transforme chaque cellule en point dont la taille suit la luminosité.
Elle sert de fond, derrière le film du jour et en tête de chaque fiche ; les
vignettes montrent l'affiche en couleur. Aucune image n'est copiée ni recalculée
par le serveur : les affiches restent des liens externes.

Ergonomie : touche `/` pour chercher depuis n'importe quelle page, bouton
« au hasard », filtres secondaires repliés, mise en page pensée pour le téléphone,
animations coupées si le système le demande (`prefers-reduced-motion`).

Bootstrap fournit la grille, la remise à zéro et les contrôles de formulaire ;
`app/static/style.css` donne au site son identité.

Toutes les ressources sont servies par le site lui-même, sans réseau de
diffusion externe : la politique de sécurité du contenu reste `default-src 'self'`.
Elles viennent des paquets npm officiels, dont l'empreinte SHA-512 a été comparée
à celle publiée par le registre.

| Ressource | Version | Licence | Ce qui est copié |
|---|---|---|---|
| Bootstrap | 5.3.9 | MIT | `bootstrap.min.css` seul, sans JavaScript |
| Bootstrap Icons | 1.13.2 | MIT | 21 icônes, insérées en SVG par `app/icones.py`, et 5 images de `static/img` |
| Pretendard | 1.3.9 | OFL 1.1 | 18 des 92 fragments officiels de la police, non modifiés |

L'étincelle à quatre branches, motif du thème, est un dessin original. Les mots
en coréen sont décoratifs : ils sont masqués aux lecteurs d'écran, le libellé
français porte le sens.

## Pages de test du TP

Le sujet demande de tester le conteneur Flask avec trois pages. Elles sont
servies sous `/tp` quand `PAGES_TP=1`, c'est-à-dire en mode TP (le mode par
défaut de `docker compose`) et en mode développement ; un lien « Pages de test
du TP » apparaît alors en pied de page. Le mode HTTPS ne les sert pas.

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
| `app/templates/`, `app/static/` | gabarits Jinja, feuille de style du thème, script, images |
| `app/static/vendor/` | Bootstrap, Pretendard et leurs licences |
| `app/icones.py` | icônes insérées dans les pages (Bootstrap Icons et étincelle du thème) |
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
| `PAGES_TP` | `1` : active les pages de test `/tp` (mode TP et développement) |
