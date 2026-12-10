"""Pages de test du conteneur Flask demandées par le sujet (partie « Développement »).

Elles ne sont montées que si PAGES_TP=1 (mode TP et mode développement de
docker compose ; jamais en mode HTTPS) :
  /tp/             une page HTML simple
  /tp/formulaire   un formulaire, traité par /tp/traitement (Python + Jinja)
  /tp/videotheque  un gabarit Jinja alimenté par un fichier JSON
"""
import json
from datetime import date
from pathlib import Path

from flask import Blueprint, render_template, request

bp = Blueprint("tp", __name__, url_prefix="/tp")

FICHIER_JSON = Path(__file__).parent / "donnees" / "videotheque.json"
SUPPORTS = ("physique", "numerique")


@bp.get("/")
def simple():
    return render_template("tp/simple.html")


@bp.get("/formulaire")
def formulaire():
    return render_template("tp/formulaire.html", supports=SUPPORTS)


@bp.post("/traitement")
def traitement():
    titre = " ".join(request.form.get("titre", "").split())
    annee = request.form.get("annee", "").strip()
    support = request.form.get("support", "")
    erreurs = []
    if not titre:
        erreurs.append("Le titre est obligatoire.")
    if not (annee.isascii() and annee.isdigit()) or not 1888 <= int(annee) <= 2100:
        erreurs.append("L'année doit être un nombre entre 1888 et 2100.")
    if support not in SUPPORTS:
        erreurs.append("Le support doit être « physique » ou « numerique ».")
    age = None if erreurs else date.today().year - int(annee)
    return render_template("tp/traitement.html", titre=titre, annee=annee, support=support,
                           age=age, erreurs=erreurs), 400 if erreurs else 200


@bp.get("/videotheque")
def videotheque():
    with FICHIER_JSON.open(encoding="utf-8") as fichier:
        donnees = json.load(fichier)
    return render_template("tp/videotheque.html", films=donnees["films"],
                           exporte_le=donnees.get("exporte_le"))
