"""Pages, session, droits d'accès et échanges avec l'API."""
import io
import json

import pytest
import requests

from conftest import FILM, connecter, envoyer, jeton_csrf, nouveau_site


def test_pages_publiques(client, api):
    for url, attendu in (("/", "Ma vidéothèque"), ("/films", "Alien"), ("/films/1", "Ridley Scott"),
                         ("/genres", "Science-fiction"), ("/connexion", "Se connecter"),
                         ("/inscription", "Créer mon compte")):
        reponse = client.get(url)
        assert reponse.status_code == 200, url
        assert attendu in reponse.get_data(as_text=True), url
    # un visiteur ne déclenche aucun appel réservé aux membres, et n'envoie aucun jeton
    assert api.appels_vers("GET", "/films/1/prets") == []
    assert all("Authorization" not in appel["entetes"] for appel in api.appels)
    assert client.get("/nimporte").status_code == 404
    assert client.get("/deconnexion").status_code == 405
    nombre = len(api.appels)
    assert client.get("/sante").json == {"statut": "ok"} and len(api.appels) == nombre


def test_filtres_transmis_a_l_api(client, api):
    client.get("/films?q=alien&genre=Science-fiction&tri=note&ordre=desc&page=2&vu=true")
    params = api.appels_vers("GET", "/films")[0]["params"]
    # « vu » est un filtre personnel : il n'est pas transmis pour un visiteur
    assert params == {"q": "alien", "genre": "Science-fiction", "tri": "note",
                      "ordre": "desc", "page": "2", "par_page": 12}
    connecter(client, api)
    client.get("/films?vu=true&mes_ajouts=true")
    assert api.appels_vers("GET", "/films")[-1]["params"]["vu"] == "true"


def test_erreur_de_l_api_affichee(client, api):
    api.repondre("GET", "/films", 400, {"erreur": {"code": 400, "message": "Tri invalide."}})
    reponse = client.get("/films?tri=x")
    assert reponse.status_code == 400 and "Tri invalide." in reponse.get_data(as_text=True)
    assert client.get("/films/999").status_code == 404


def test_api_indisponible(client, monkeypatch):
    import app.api

    def panne(*args, **kwargs):
        raise requests.ConnectionError("connexion refusée vers http://api.test")

    monkeypatch.setattr(app.api.requests, "request", panne)
    reponse = client.get("/")
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 503 and "momentanément indisponible" in page
    assert "api.test" not in page          # aucun détail technique dans la page


def test_contenu_echappe(client, api):
    piege = {**FILM, "titre": "<script>alert(1)</script>", "synopsis": "<img src=x onerror=alert(2)>",
             "genres": ['"><b>gras'], "affiche_url": 'https://exemple.fr/a.jpg" onload="alert(3)'}
    api.repondre("GET", "/films/1", 200, {"film": piege})
    api.repondre("GET", "/films/1/avis", 200, {"avis": [{
        "utilisateur_id": 3, "auteur": "<i>Bob</i>", "note": 5,
        "commentaire": "<script>alert(4)</script>", "date_avis": "2026-11-10T10:00:00+00:00"}]})
    page = client.get("/films/1").get_data(as_text=True)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    for brut in ("<script>alert", "<img src=x", "<b>gras", "<i>Bob</i>", '" onload="'):
        assert brut not in page, brut


def test_liens_externes(client, api):
    film = {**FILM, "bande_annonce_url": "https://www.youtube.com/watch?v=abc",
            "wikipedia_url": "https://fr.wikipedia.org/wiki/Alien,_le_huiti%C3%A8me_passager"}
    api.repondre("GET", "/films/1", 200, {"film": film})
    page = client.get("/films/1").get_data(as_text=True)
    for url in (film["bande_annonce_url"], film["wikipedia_url"]):
        assert f'href="{url}" target="_blank" rel="noopener noreferrer external"' in page
    assert "Bande-annonce" in page and "Wikipédia" in page and "youtube.com" in page
    # un lien qui ne commence pas par https:// n'est jamais écrit dans la page
    piege = {**FILM, "bande_annonce_url": "javascript:alert(1)", "wikipedia_url": "data:text/html,x"}
    api.repondre("GET", "/films/1", 200, {"film": piege})
    page = client.get("/films/1").get_data(as_text=True)
    assert "javascript:" not in page and "data:text" not in page and "Bande-annonce" not in page


def test_film_du_jour_et_hasard(client, api):
    page = client.get("/").get_data(as_text=True)
    du_jour = [a["params"] for a in api.appels_vers("GET", "/films") if a["params"].get("par_page") == 1]
    assert du_jour and du_jour[0]["tri"] == "titre" and du_jour[0]["page"] == 1   # 1 film au catalogue
    assert "Film du jour" in page and "Alien" in page
    reponse = client.get("/films/hasard")
    assert reponse.status_code == 302 and reponse.headers["Location"].endswith("/films/1")
    api.repondre("GET", "/films", 200, {"films": [], "pagination": {**PAGINATION_VIDE}})
    reponse = client.get("/films/hasard", follow_redirects=True)
    assert "La vidéothèque est vide" in reponse.get_data(as_text=True)


PAGINATION_VIDE = {"page": 1, "par_page": 1, "total": 0, "pages": 1}


def test_entetes_de_securite(client):
    reponse = client.get("/connexion")
    csp = reponse.headers["Content-Security-Policy"]
    for regle in ("default-src 'self'", "script-src 'self'", "style-src 'self'",
                  "frame-ancestors 'none'", "form-action 'self'", "object-src 'none'"):
        assert regle in csp
    assert "unsafe-inline" not in csp
    assert reponse.headers["X-Content-Type-Options"] == "nosniff"
    assert reponse.headers["X-Frame-Options"] == "DENY"
    assert reponse.headers["Referrer-Policy"] == "same-origin"
    assert reponse.headers["Cache-Control"] == "no-store"
    cookie = reponse.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Secure" not in cookie
    # aucun script ni style écrit dans la page : la CSP stricte ne casse rien
    page = reponse.get_data(as_text=True)
    assert "onclick=" not in page and "onsubmit=" not in page and "style=" not in page
    assert "no-store" not in client.get("/static/style.css").headers.get("Cache-Control", "")


def test_cookie_securise_en_https(api, monkeypatch):
    monkeypatch.setenv("COOKIES_SECURISES", "1")
    cookie = nouveau_site().test_client().get("/connexion").headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie


def test_csrf(client, api):
    identifiants = {"email": "alice@exemple.fr", "mot_de_passe": "phrase-de-passe"}
    assert client.post("/connexion", data=identifiants).status_code == 400
    jeton_csrf(client)
    assert client.post("/connexion", data={**identifiants, "csrf": "faux"}).status_code == 400
    assert client.post("/deconnexion").status_code == 400
    assert api.appels_vers("POST", "/auth/connexion") == []       # rien n'est parti vers l'API
    connecter(client, api)
    assert len(api.appels_vers("POST", "/auth/connexion")) == 1
    # connecté : un formulaire sans jeton (envoyé depuis un autre site) reste refusé
    assert client.post("/films/1/supprimer").status_code == 400
    assert api.appels_vers("DELETE", "/films/1") == []


def test_pages_reservees_aux_connectes(client, api):
    for url in ("/prets", "/compte", "/films/nouveau", "/films/1/modifier", "/films/1/preter",
                "/export", "/admin/utilisateurs", "/admin/journal", "/admin/import"):
        reponse = client.get(url)
        assert reponse.status_code == 302, url
        assert reponse.headers["Location"].startswith("/connexion?suite="), url
    for url in ("/films/1/supprimer", "/films/1/avis", "/genres", "/prets/1/retour",
                "/admin/utilisateurs/3"):
        assert envoyer(client, url).headers["Location"].startswith("/connexion"), url
    assert [a for a in api.appels if a["methode"] != "GET"] == []


def test_connexion_et_jeton(client, api):
    reponse = client.get("/films/nouveau")
    suite = reponse.headers["Location"].split("suite=")[1]
    assert suite == "/films/nouveau"
    api.repondre("POST", "/auth/connexion", 200, {
        "jeton": "jeton-membre", "expire_dans_s": 14400,
        "utilisateur": {"id": 2, "nom": "Alice", "role": "membre"}})
    reponse = envoyer(client, "/connexion", {
        "email": "alice@exemple.fr", "mot_de_passe": "phrase-de-passe", "suite": suite})
    assert reponse.headers["Location"] == "/films/nouveau"
    appel = api.appels_vers("POST", "/auth/connexion")[0]
    assert appel["json"] == {"email": "alice@exemple.fr", "mot_de_passe": "phrase-de-passe"}
    assert "Authorization" not in appel["entetes"]

    # les appels suivants portent le jeton ; le mot de passe n'est conservé nulle part
    page = client.get("/films/1").get_data(as_text=True)
    assert api.appels[-1]["entetes"]["Authorization"] == "Bearer jeton-membre"
    assert api.appels_vers("GET", "/films/1/prets") != []
    assert "Alice" in page and "Déconnexion" in page
    with client.session_transaction() as session:
        assert set(session) == {"jeton", "utilisateur", "csrf"}
        assert "phrase-de-passe" not in str(dict(session))


def test_connexion_refusee(client, api):
    for code, message in ((401, "Adresse e-mail ou mot de passe incorrect."),
                          (403, "Ce compte est en attente de validation ou a été désactivé."),
                          (429, "Trop de tentatives. Réessayez dans 15 min.")):
        api.repondre("POST", "/auth/connexion", code, {"erreur": {"code": code, "message": message}})
        reponse = envoyer(client, "/connexion", {"email": "a@b.fr", "mot_de_passe": "x"})
        assert reponse.status_code == code and message in reponse.get_data(as_text=True)
        with client.session_transaction() as session:
            assert "jeton" not in session


@pytest.mark.parametrize("cible", [
    "https://exemple.org/", "//exemple.org/", "/\\exemple.org/", "\\\\exemple.org",
    "javascript:alert(1)", "exemple.org", "/chemin\nLocation: https://exemple.org", "/" + "a" * 600,
])
def test_redirection_externe_refusee(client, api, cible):
    api.repondre("POST", "/auth/connexion", 200, {
        "jeton": "j", "utilisateur": {"id": 2, "nom": "Alice", "role": "membre"}})
    reponse = envoyer(client, "/connexion", {"email": "a@b.fr", "mot_de_passe": "x", "suite": cible})
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/"


def test_redirection_interne_acceptee(client, api):
    api.repondre("POST", "/auth/connexion", 200, {
        "jeton": "j", "utilisateur": {"id": 2, "nom": "Alice", "role": "membre"}})
    reponse = envoyer(client, "/connexion",
                      {"email": "a@b.fr", "mot_de_passe": "x", "suite": "/films?q=alien&page=2"})
    assert reponse.headers["Location"] == "/films?q=alien&page=2"


def test_jeton_expire(client, api):
    connecter(client, api)
    api.repondre("GET", "/prets", 401, {"erreur": {"code": 401, "message": "Jeton invalide ou expiré."}})
    reponse = client.get("/prets")
    assert reponse.status_code == 302 and reponse.headers["Location"] == "/connexion?suite=/prets"
    with client.session_transaction() as session:
        assert "jeton" not in session and "utilisateur" not in session


def test_deconnexion(client, api):
    connecter(client, api)
    api.repondre("POST", "/auth/deconnexion", 204)
    assert envoyer(client, "/deconnexion").headers["Location"] == "/"
    # le jeton est révoqué côté API, puis la session locale est vidée
    assert api.appels_vers("POST", "/auth/deconnexion")[0]["entetes"]["Authorization"] == "Bearer jeton-membre"
    with client.session_transaction() as session:
        assert "jeton" not in session
    # API en panne : la session locale est fermée quand même
    connecter(client, api)
    api.repondre("POST", "/auth/deconnexion", 503, {"erreur": {"code": 503, "message": "Indisponible"}})
    envoyer(client, "/deconnexion")
    with client.session_transaction() as session:
        assert "jeton" not in session


def test_inscription(client, api):
    page = client.get("/inscription").get_data(as_text=True)
    # la règle de l'API est rappelée, et vérifiée aussi par le navigateur avant l'envoi
    assert "dont un chiffre et un caractère spécial" in page
    assert r'pattern="(?=.*[0-9])(?=.*[^\p{L}\p{N}]).*"' in page
    saisie = {"nom": "Alice", "email": "alice@exemple.fr", "mot_de_passe": "phrase-de-passe-2026"}
    reponse = envoyer(client, "/inscription", {**saisie, "confirmation": "autre-chose"})
    assert reponse.status_code == 400 and "pas identiques" in reponse.get_data(as_text=True)
    assert api.appels_vers("POST", "/auth/inscription") == []

    api.repondre("POST", "/auth/inscription", 400, {"erreur": {
        "code": 400, "message": "Données invalides.",
        "details": {"mot_de_passe": "Mot de passe trop simple ou trop courant."}}})
    reponse = envoyer(client, "/inscription", {**saisie, "confirmation": saisie["mot_de_passe"]})
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 400 and "trop simple" in page
    assert saisie["mot_de_passe"] not in page  # le mot de passe n'est jamais réaffiché

    # mode « validation » : compte créé mais pas de session
    api.repondre("POST", "/auth/inscription", 201, {
        "en_attente": True, "utilisateur": {"id": 5, "nom": "Alice", "role": "membre"}})
    reponse = envoyer(client, "/inscription", {**saisie, "confirmation": saisie["mot_de_passe"]})
    assert reponse.headers["Location"] == "/connexion"
    with client.session_transaction() as session:
        assert "jeton" not in session
    assert "administrateur doit l" in client.get("/connexion").get_data(as_text=True)

    # mode « ouverte » : session ouverte aussitôt
    api.repondre("POST", "/auth/inscription", 201, {
        "en_attente": False, "jeton": "jeton-neuf",
        "utilisateur": {"id": 5, "nom": "Alice", "role": "membre"}})
    envoyer(client, "/inscription", {**saisie, "confirmation": saisie["mot_de_passe"]})
    with client.session_transaction() as session:
        assert session["jeton"] == "jeton-neuf"


def test_limite_des_essais_par_adresse(api):
    client = nouveau_site(ESSAIS_AUTH_MAX=3).test_client()
    api.repondre("POST", "/auth/connexion", 401, {"erreur": {"code": 401, "message": "Incorrect."}})
    identifiants = {"email": "a@b.fr", "mot_de_passe": "x"}
    codes = [envoyer(client, "/connexion", identifiants).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]
    assert len(api.appels_vers("POST", "/auth/connexion")) == 3     # les essais en trop ne partent pas
    reponse = envoyer(client, "/connexion", identifiants)
    assert 0 < int(reponse.headers["Retry-After"]) <= 300
    assert client.get("/connexion").status_code == 200              # consulter la page reste possible
    # une autre adresse IP n'est pas pénalisée
    autre = envoyer(client, "/connexion", identifiants, environ_overrides={"REMOTE_ADDR": "10.0.0.9"})
    assert autre.status_code == 401


def test_actions_selon_les_droits(client, api):
    connecter(client, api)
    page = client.get("/films/1").get_data(as_text=True)
    assert "Modifier" not in page and "Supprimer" not in page and "Prêter" in page
    api.repondre("GET", "/films/1", 200, {"film": {**FILM, "modifiable": True}})
    page = client.get("/films/1").get_data(as_text=True)
    assert "Modifier" in page and "Supprimer" in page
    # même si le bouton est masqué, c'est l'API qui refuse : le site relaie le 403
    api.repondre("PUT", "/films/1", 403, {"erreur": {"code": 403, "message": "Réservé à l'auteur."}})
    reponse = envoyer(client, "/films/1/modifier", {"titre": "Piraté", "support": "physique"})
    assert reponse.status_code == 403 and "Réservé à l&#39;auteur." in reponse.get_data(as_text=True)


def test_formulaire_film(client, api):
    connecter(client, api)
    api.repondre("POST", "/films", 400, {"erreur": {"code": 400, "message": "Données invalides.",
                                                    "details": {"annee": "Doit être un entier entre 1888 et 2100."}}})
    saisie = {"titre": " Alien ", "annee": "mille", "duree_min": "117", "support": "physique",
              "genres": "Science-fiction", "nouveaux_genres": "Horreur, , Culte ", "synopsis": ""}
    reponse = envoyer(client, "/films/nouveau", saisie)
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 400 and "entier entre 1888 et 2100" in page
    assert 'value="Alien"' in page          # la saisie est conservée
    envoye = api.appels_vers("POST", "/films")[0]["json"]
    assert envoye == {"titre": "Alien", "titre_original": None, "realisateur": None, "synopsis": None,
                      "format": None, "emplacement": None, "affiche_url": None,
                      "bande_annonce_url": None, "wikipedia_url": None, "annee": "mille",
                      "duree_min": 117, "support": "physique",
                      "genres": ["Science-fiction", "Horreur", "Culte"]}

    api.repondre("POST", "/films", 201, {"film": FILM})
    assert envoyer(client, "/films/nouveau", saisie).headers["Location"] == "/films/1"


def test_avis_et_prets(client, api):
    connecter(client, api)
    api.repondre("PUT", "/films/1/avis", 201, {"avis": {"note": 8}})
    reponse = envoyer(client, "/films/1/avis", {"note": "8", "commentaire": " Très bon. "})
    assert reponse.headers["Location"] == "/films/1#avis"
    assert api.appels_vers("PUT", "/films/1/avis")[0]["json"] == {"note": 8, "commentaire": "Très bon."}
    envoyer(client, "/films/1/avis", {"note": "", "commentaire": ""})
    assert api.appels_vers("PUT", "/films/1/avis")[1]["json"] == {"note": None, "commentaire": None}

    api.repondre("POST", "/films/1/prets", 409, {"erreur": {"code": 409, "message": "Ce film est déjà prêté."}})
    reponse = envoyer(client, "/films/1/preter", {"emprunteur": "Léa"})
    assert reponse.status_code == 409 and "déjà prêté" in reponse.get_data(as_text=True)
    api.repondre("POST", "/prets/4/retour", 200, {"pret": {"film_titre": "Alien"}})
    reponse = envoyer(client, "/prets/4/retour", {"suite": "https://exemple.org/"})
    assert reponse.headers["Location"] == "/prets"


def test_administration_reservee(client, api):
    connecter(client, api, role="membre")
    for url in ("/admin/utilisateurs", "/admin/journal", "/admin/import"):
        reponse = client.get(url)
        assert reponse.status_code == 403 and "réservée aux administrateurs" in reponse.get_data(as_text=True)
    assert envoyer(client, "/admin/utilisateurs/3", {"action": "promouvoir"}).status_code == 403
    assert envoyer(client, "/genres/1/supprimer").status_code == 403
    assert envoyer(client, "/prets/1/supprimer").status_code == 403
    assert [a for a in api.appels if a["chemin"].startswith(("/utilisateurs", "/journal", "/import"))] == []
    page = client.get("/films").get_data(as_text=True)
    assert "Journal" not in page and "Importer" not in page and "Exporter (JSON)" in page


def test_administration(client, api):
    connecter(client, api, role="admin", identifiant=1)
    comptes = [
        {"id": 1, "nom": "Admin", "email": "admin@exemple.fr", "role": "admin", "actif": True,
         "date_creation": "2026-11-01T08:00:00+00:00", "derniere_connexion": "2026-11-10T08:00:00+00:00"},
        {"id": 3, "nom": "Bob", "email": "bob@exemple.fr", "role": "membre", "actif": False,
         "date_creation": "2026-11-09T08:00:00+00:00", "derniere_connexion": None},
    ]
    api.repondre("GET", "/utilisateurs", 200, {
        "utilisateurs": comptes, "pagination": {"page": 1, "par_page": 50, "total": 2, "pages": 1}})
    page = client.get("/admin/utilisateurs").get_data(as_text=True)
    assert "En attente" in page and "Votre compte" in page and page.count('value="activer"') == 1

    api.repondre("PATCH", "/utilisateurs/3", 200, {"utilisateur": {**comptes[1], "actif": True}})
    envoyer(client, "/admin/utilisateurs/3", {"action": "activer"})
    assert api.appels_vers("PATCH", "/utilisateurs/3")[0]["json"] == {"actif": True}
    # une action inconnue ne part jamais vers l'API
    assert envoyer(client, "/admin/utilisateurs/3", {"action": "detruire"}).status_code == 400
    assert len(api.appels_vers("PATCH", "/utilisateurs/3")) == 1

    api.repondre("GET", "/journal", 200, {
        "journal": [{"id": 9, "date_action": "2026-11-10T17:05:00+00:00", "utilisateur_id": None,
                     "utilisateur_nom": None, "action": "connexion_echec",
                     "cible": "bob@exemple.fr", "details": None}],
        "actions": ["connexion_echec"], "pagination": {"page": 1, "par_page": 50, "total": 1, "pages": 1}})
    page = client.get("/admin/journal?action=connexion_echec").get_data(as_text=True)
    assert "Échec de connexion" in page and "10/11/2026 à 18:05" in page    # heure de Paris
    assert api.appels_vers("GET", "/journal")[0]["params"]["action"] == "connexion_echec"


def test_export_et_import(client, api):
    connecter(client, api, role="admin", identifiant=1)
    catalogue = {"format": "videotheque-rt0705", "version": 1, "films": [{"titre": "Amélie"}]}
    api.repondre("GET", "/export", 200, catalogue)
    reponse = client.get("/export")
    assert reponse.mimetype == "application/json"
    assert reponse.headers["Content-Disposition"].startswith('attachment; filename="videotheque-')
    assert json.loads(reponse.get_data(as_text=True)) == catalogue
    assert "Amélie" in reponse.get_data(as_text=True)       # accents conservés

    def importer(contenu):
        donnees = {} if contenu is None else {"fichier": (io.BytesIO(contenu), "films.json")}
        return envoyer(client, "/admin/import", donnees, content_type="multipart/form-data")

    for contenu, message in ((None, "Choisissez un fichier"), (b"pas du json", "JSON valide"),
                             (b"[1, 2]", "liste « films »"), (b"[" * 5000, "JSON valide"),
                             (b" " * (512 * 1024 + 1), "trop volumineux"),
                             (b"\xff\xfe\x00", "JSON valide")):
        reponse = importer(contenu)
        assert reponse.status_code == 400 and message in reponse.get_data(as_text=True), message
    assert api.appels_vers("POST", "/import") == []

    api.repondre("POST", "/import", 400, {"erreur": {"code": 400, "message": "Import refusé.",
                                                     "details": {"films[0].titre": "Obligatoire."}}})
    reponse = importer(json.dumps({"films": [{"titre": ""}]}).encode())
    assert reponse.status_code == 400 and "films[0].titre" in reponse.get_data(as_text=True)

    api.repondre("POST", "/import", 200, {"importes": 1, "ignores": ["Alien"]})
    reponse = importer(json.dumps(catalogue).encode())
    assert reponse.status_code == 200 and "1 film importé, 1 déjà présent : Alien" in reponse.get_data(as_text=True)
    assert api.appels_vers("POST", "/import")[-1]["json"] == {"films": [{"titre": "Amélie"}]}


def test_compte(client, api):
    connecter(client, api)
    profil = {"id": 2, "nom": "Alice", "email": "alice@exemple.fr", "role": "membre", "actif": True,
              "date_creation": "2026-11-01T08:00:00+00:00", "derniere_connexion": None}
    api.repondre("GET", "/auth/moi", 200, {"utilisateur": profil})
    page = client.get("/compte").get_data(as_text=True)
    assert "alice@exemple.fr" in page and "dont un chiffre et un caractère spécial" in page

    reponse = envoyer(client, "/compte/mot-de-passe", {
        "ancien": "ancienne-phrase", "nouveau": "nouvelle-phrase-2026", "confirmation": "différente"})
    assert reponse.status_code == 400 and api.appels_vers("POST", "/auth/mot-de-passe") == []

    api.repondre("POST", "/auth/mot-de-passe", 200, {"jeton": "jeton-apres-changement", "utilisateur": profil})
    envoyer(client, "/compte/mot-de-passe", {
        "ancien": "ancienne-phrase", "nouveau": "nouvelle-phrase-2026", "confirmation": "nouvelle-phrase-2026"})
    with client.session_transaction() as session:
        assert session["jeton"] == "jeton-apres-changement"     # l'ancien jeton a été révoqué par l'API


def test_pages_du_tp(api):
    assert nouveau_site().test_client().get("/tp/").status_code == 404      # absentes par défaut
    client = nouveau_site(PAGES_TP=True).test_client()
    assert "Page HTML simple" in client.get("/tp/").get_data(as_text=True)
    assert client.get("/tp/formulaire").status_code == 200
    page = client.get("/tp/videotheque").get_data(as_text=True)
    assert "Les Tontons flingueurs" in page and "1 h 45" in page
    reponse = envoyer(client, "/tp/traitement", {"titre": "<b>Alien</b>", "annee": "1979", "support": "physique"})
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 200 and "Formulaire valide" in page and "&lt;b&gt;Alien&lt;/b&gt;" in page
    reponse = envoyer(client, "/tp/traitement", {"titre": "", "annee": "²", "support": "vhs"})
    assert reponse.status_code == 400 and reponse.get_data(as_text=True).count("<li>") == 3
    assert api.appels == []     # ces pages n'appellent pas l'API
