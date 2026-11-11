// Seul script du site. Il est servi comme fichier statique : la politique de
// sécurité du contenu (CSP) interdit tout script écrit dans les pages.
//
// Demande une confirmation avant d'envoyer un formulaire marqué data-confirmer.
document.addEventListener("submit", function (evenement) {
  var message = evenement.target.getAttribute("data-confirmer");
  if (message && !window.confirm(message)) {
    evenement.preventDefault();
  }
});
