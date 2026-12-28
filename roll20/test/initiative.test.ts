import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import { setImmediate } from "node:timers/promises";

import { Game, wait } from "./game.ts";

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

async function waitForStats(ms: number): Promise<void> {
  wait(ms);
  await setImmediate();
}

function setTurns(...turns: [string, number][]): void {
  game.campaign.set({ turnorder: JSON.stringify(turns.map(([id, pr]) => ({ id, pr }))) });
}

function turns(): [string, number][] {
  const order = JSON.parse(game.campaign.get("turnorder")) as { id: string; pr: number }[];
  return order.map(({ id, pr }) => [id, pr]);
}

test("!initiative starts the combat music", async () => {
  await rollInitiative();
  assert.deepEqual(game.playing(), ["drums"]);
});

test("!initiative opens a turn order with the highest roll first", async () => {
  game.addToken("goblin", { attribute: "3" });
  game.addToken("wolf", { sheetItem: 2 });
  game.addToken("troll", {});
  // The first number picks the music.
  game.rolls.push(1, 5, 15, 12);
  await rollInitiative();
  assert.deepEqual(turns(), [
    ["wolf", 17],
    ["troll", 12],
    ["goblin", 8],
  ]);
  assert.equal(game.campaign.get("initiativepage"), "start");
  assert.deepEqual(game.whispers, []);
});

test("players roll for themselves", async () => {
  game.addToken("frodo", { controlledby: "player" });
  game.addToken("sam", { controlledby: "gm,player" });
  game.addToken("horse", { controlledby: "all" });
  game.addToken("goblin", { controlledby: "gm" });
  await rollInitiative();
  assert.deepEqual(turns(), [["goblin", 1]]);
});

test("the last fight's turn order is cleared, even without non-player characters", async () => {
  setTurns(["frodo", 4]);
  await rollInitiative();
  assert.deepEqual(turns(), []);
});

test("a player's roll during the command is kept", async () => {
  game.addToken("goblin", { sheetItem: 2 });
  game.say("!initiative");
  setTurns(["frodo", 14]);
  await setImmediate();
  assert.deepEqual(turns(), [
    ["frodo", 14],
    ["goblin", 3],
  ]);
});

test("only visible character tokens on the players' map get a turn", async () => {
  game.addToken("goblin", {});
  game.addToken("hidden", {}, { layer: "gmlayer" });
  game.addToken("elsewhere", {}, { pageid: "rivendell" });
  game.addToken("tree", {}, { represents: "" });
  await rollInitiative();
  assert.deepEqual(turns(), [["goblin", 1]]);
});

test("a monster joins the turn order when its stats have loaded", async () => {
  game.addToken("goblin", { loading: true });
  game.addToken("another goblin", {}, { represents: "goblin" });
  game.addToken("wolf", { sheetItem: 2 });
  await rollInitiative();
  assert.deepEqual(turns(), [["wolf", 3]]);
  assert.equal(game.whispers.length, 1);
  assert.match(game.whispers[0] ?? "", /Waiting for stats .*: goblin\.$/);

  await waitForStats(5000);
  setTurns(["frodo", 14], ["wolf", 3]);
  game.addCharacter("goblin", { sheetItem: 5 });
  await waitForStats(1000);
  assert.deepEqual(turns(), [
    ["frodo", 14],
    ["goblin", 6],
    ["another goblin", 6],
    ["wolf", 3],
  ]);

  await waitForStats(60_000);
  assert.equal(turns().length, 4);
  assert.equal(game.whispers.length, 1);
});

test("a monster whose stats never load is left out, and the GM hears what to do", async () => {
  game.addToken("goblin", { loading: true });
  await rollInitiative();
  await waitForStats(60_000);
  assert.deepEqual(turns(), []);
  assert.equal(game.whispers.length, 2);
  assert.match(game.whispers[1] ?? "", /not in the turn order: goblin\. .*drag the monster in again/);
});

test("closing the turn order ends the wait for stats", async () => {
  game.addToken("goblin", { loading: true });
  await rollInitiative();
  game.showTurnOrder(false);
  game.addCharacter("goblin", { sheetItem: 3 });
  await waitForStats(60_000);
  assert.deepEqual(turns(), []);
  assert.equal(game.whispers.length, 1);
});

test("a new !initiative replaces the wait for stats", async () => {
  game.addToken("goblin", { loading: true });
  await rollInitiative();
  await rollInitiative();
  game.addCharacter("goblin", { sheetItem: 3 });
  await waitForStats(60_000);
  assert.deepEqual(turns(), [["goblin", 4]]);
});
