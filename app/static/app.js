// Seul script du site. Il est servi comme fichier statique : la politique de
// sécurité du contenu (CSP) interdit tout script écrit dans les pages.
// Le site fonctionne entièrement sans lui : il n'ajoute que du confort.

// Demande une confirmation avant d'envoyer un formulaire marqué data-confirmer.
document.addEventListener("submit", function (evenement) {
  var message = evenement.target.getAttribute("data-confirmer");
  if (message && !window.confirm(message)) {
    evenement.preventDefault();
  }
});

// Touche « / » : place le curseur dans la recherche de la page, ou ouvre celle
// du catalogue (lien loupe de l'en-tête). Sans effet pendant une saisie.
document.addEventListener("keydown", function (evenement) {
  var cible = evenement.target;
  if (evenement.key !== "/" || evenement.ctrlKey || evenement.metaKey || evenement.altKey ||
      cible.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(cible.tagName)) {
    return;
  }
  var champ = document.querySelector("main input[type=search]");
  var lien = document.querySelector(".entete-recherche");
  if (champ) {
    evenement.preventDefault();
    champ.focus();
    champ.select();
  } else if (lien) {
    evenement.preventDefault();
    window.location.href = lien.href;
  }
});

// Arrivée par le lien loupe (#recherche) : curseur directement dans le champ.
if (window.location.hash === "#recherche") {
  var recherche = document.getElementById("recherche");
  if (recherche) {
    recherche.focus();
  }
}
