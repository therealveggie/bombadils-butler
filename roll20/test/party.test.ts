import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { setImmediate } from "node:timers/promises";

import { Game } from "./game.ts";

const PICTURE = "https://files.d20.io/images/1/abc/max.png?123";
const MARKETPLACE_PICTURE = "https://files.d20.io/marketplace/1/abc/max.png?123";

let game: Game;

beforeEach(() => {
  game = new Game();
});

async function loadParty(): Promise<void> {
  game.say("!party");
  await setImmediate();
}

test("!party puts every player's token in the middle of the players' map", async () => {
  game.addCharacter("frodo", { controlledby: "player", picture: PICTURE });
  game.addCharacter("sam", { controlledby: "gm,player", picture: PICTURE });
  await loadParty();
  // The map is 20 by 10 squares of 70 pixels.
  const places = game.tokens.map((token) => [
    token.get("represents"),
    token.get("pageid"),
    token.get("left"),
    token.get("top"),
  ]);
  assert.deepEqual(places, [
    ["frodo", "start", 665, 385],
    ["sam", "start", 735, 385],
  ]);
  assert.equal(game.tokens[0]?.get("imgsrc"), "https://files.d20.io/images/1/abc/thumb.png?123");
  assert.deepEqual(game.whispers, []);
});

test("characters that no player controls are left out", async () => {
  game.addCharacter("frodo", { controlledby: "player", picture: PICTURE });
  game.addCharacter("goblin", { picture: PICTURE });
  game.addCharacter("gandalf", { controlledby: "gm", picture: PICTURE });
  await loadParty();
  assert.deepEqual(
    game.tokens.map((token) => token.get("represents")),
    ["frodo"],
  );
});

test("a character that is already on the map gets no second token", async () => {
  game.addToken("frodo", { controlledby: "player", picture: PICTURE });
  game.addToken("sam", { controlledby: "player", picture: PICTURE }, { pageid: "rivendell" });
  await loadParty();
  const here = game.tokens.filter((token) => token.get("pageid") === "start");
  assert.deepEqual(
    here.map((token) => token.get("represents")),
    ["frodo", "sam"],
  );
});

test("the GM hears which characters could not be added", async () => {
  game.addCharacter("frodo", { controlledby: "player", picture: PICTURE });
  game.addCharacter("sam", { controlledby: "player" });
  game.addCharacter("pippin", { controlledby: "player", picture: MARKETPLACE_PICTURE });
  await loadParty();
  await loadParty();
  assert.equal(game.tokens.length, 1);
  for (const whisper of game.whispers) assert.match(whisper, /^\/w gm .*: sam, pippin\.$/);
  assert.equal(game.whispers.length, 2);
});

test("the GM hears when no player has a character", async () => {
  await loadParty();
  assert.match(game.whispers[0] ?? "", /^\/w gm No characters/);
});
