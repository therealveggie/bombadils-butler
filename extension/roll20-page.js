// Runs inside the Roll20 page itself, because content.js can't see Roll20's own objects.
// Notes on the page whether the turn order is open and what the maps are called, for
// content.js to read.

const notes = document.documentElement.dataset;

function noteTurnOrder() {
  notes.butlerTurnOrder = Campaign.get("initiativepage") ? "open" : "closed";
}

function noteMaps() {
  const maps = Campaign.pages.models.filter((page) => !page.get("archived"));
  notes.butlerMaps = JSON.stringify(maps.map((page) => page.get("name")));
}

// Until the game has loaded, an open turn order would look closed.
function watchGame() {
  if (typeof Campaign === "undefined" || !Campaign.get?.("playerpageid")) {
    setTimeout(watchGame, 1000);
    return;
  }
  Campaign.on("change:initiativepage", noteTurnOrder);
  Campaign.pages.on("add remove reset change:name change:archived", noteMaps);
  noteTurnOrder();
  noteMaps();
}

watchGame();
