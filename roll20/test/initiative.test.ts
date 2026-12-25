import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { setImmediate } from "node:timers/promises";

import { Game } from "./game.ts";

let game: Game;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  game = new Game();
});

async function rollInitiative(): Promise<void> {
  game.say("!initiative");
  await setImmediate();
}

function turns(): [string, number][] {
  const order = JSON.parse(game.campaign.get("turnorder") || "[]") as { id: string; pr: number }[];
  return order.map(({ id, pr }) => [id, pr]);
}

test("!initiative starts the combat music", async () => {
  await rollInitiative();
  assert.deepEqual(game.playing(), ["drums"]);
});

test("!initiative opens a turn order with the highest roll first", async () => {
  game.addToken("frodo", { attribute: "3" });
  game.addToken("sam", { sheetItem: 2 });
  game.addToken("troll", {});
  // The first number picks the music.
  game.rolls.push(1, 5, 15, 12);
  await rollInitiative();
  assert.deepEqual(turns(), [
    ["sam", 17],
    ["troll", 12],
    ["frodo", 8],
  ]);
  assert.equal(game.campaign.get("initiativepage"), "start");
  assert.deepEqual(game.whispers, []);
});

test("only visible character tokens on the players' map get a turn", async () => {
  game.addToken("frodo", {});
  game.addToken("hidden", {}, { layer: "gmlayer" });
  game.addToken("elsewhere", {}, { pageid: "rivendell" });
  game.addToken("tree", {}, { represents: "" });
  await rollInitiative();
  assert.deepEqual(turns(), [["frodo", 1]]);
});

test("without tokens the turn order stays as it is, and the GM hears why", async () => {
  game.campaign.set({ turnorder: '[{"id":"frodo","pr":4}]' });
  await rollInitiative();
  assert.deepEqual(turns(), [["frodo", 4]]);
  assert.match(game.whispers[0] ?? "", /^\/w gm .*no character tokens/);
});
