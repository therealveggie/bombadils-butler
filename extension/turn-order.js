// Runs inside the Roll20 page itself, because content.js can't see Roll20's own objects.
// Notes on the page whether the turn order is open, for content.js to read.

function noteTurnOrder() {
  const isOpen = Boolean(Campaign.get("initiativepage"));
  document.documentElement.dataset.butlerTurnOrder = isOpen ? "open" : "closed";
}

// Until the game has loaded, an open turn order would look closed.
function watchTurnOrder() {
  if (typeof Campaign === "undefined" || !Campaign.get?.("playerpageid")) {
    setTimeout(watchTurnOrder, 1000);
    return;
  }
  Campaign.on("change:initiativepage", noteTurnOrder);
  noteTurnOrder();
}

watchTurnOrder();
