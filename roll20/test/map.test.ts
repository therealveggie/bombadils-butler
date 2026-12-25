import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { Game } from "./game.ts";

let game: Game;

beforeEach(() => {
  game = new Game();
});

for (const name of ["Rivendell", "rivendell", "The Prancing Pony"]) {
  test(`!map ${name} moves all the players there`, () => {
    game.campaign.set({ playerspecificpages: { sam: "start" } });
    game.say(`!map ${name}`);
    assert.equal(game.campaign.get("playerpageid"), name.toLowerCase());
    assert.equal(game.campaign.get("playerspecificpages"), false);
    assert.deepEqual(game.whispers, []);
  });
}

for (const name of ["Mordor", "Old Forest"]) {
  test(`!map ${name} moves nobody and tells the GM, as it's unknown or archived`, () => {
    game.campaign.set({ playerspecificpages: { sam: "rivendell" } });
    game.say(`!map ${name}`);
    assert.equal(game.campaign.get("playerpageid"), "start");
    assert.deepEqual(game.campaign.get("playerspecificpages"), { sam: "rivendell" });
    assert.match(game.whispers[0] ?? "", new RegExp(`^/w gm .*${name}`));
  });
}
