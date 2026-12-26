import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";

import { Game, wait } from "./game.ts";

let game: Game;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  game = new Game();
});

function say(command: string): void {
  game.say(command);
  wait(5000);
}

function showTurnOrder(pageId: string | false): void {
  game.showTurnOrder(pageId);
  wait(5000);
}

test("closing the turn order goes back to the mood from before the fight", () => {
  say("!mood tavern");
  say("!initiative");
  assert.deepEqual(game.playing(), ["drums"]);
  showTurnOrder(false);
  assert.deepEqual(game.playing(), ["lute"]);
});

test("!end-combat closes the turn order and goes back to the earlier mood", () => {
  say("!mood ambiance");
  say("!initiative");
  say("!end-combat");
  assert.equal(game.campaign.get("initiativepage"), false);
  assert.deepEqual(game.playing(), ["rain"]);
  assert.deepEqual(game.whispers, []);
});

test("a fight that began as !mood combat also remembers the mood from before", () => {
  say("!mood tavern");
  say("!mood combat");
  say("!initiative");
  showTurnOrder(false);
  assert.deepEqual(game.playing(), ["lute"]);
});

test("a second !initiative in the same fight keeps the mood from before it", () => {
  say("!mood tavern");
  say("!initiative");
  game.finish("drums");
  say("!initiative");
  showTurnOrder(false);
  assert.deepEqual(game.playing(), ["lute"]);
});

test("a fight that began in silence ends in silence", () => {
  say("!mood tavern");
  say("!mood stop");
  say("!initiative");
  showTurnOrder(false);
  assert.deepEqual(game.playing(), []);
});

test("a mood picked during the fight stays when the turn order closes", () => {
  say("!mood ambiance");
  say("!initiative");
  say("!mood tavern");
  showTurnOrder(false);
  assert.deepEqual(game.playing(), ["lute"]);
});

test("moving the turn order to another page doesn't end the fight", () => {
  say("!mood tavern");
  say("!initiative");
  showTurnOrder("rivendell");
  assert.deepEqual(game.playing(), ["drums"]);
});

test("the mood from before the fight survives a sandbox restart", () => {
  say("!mood tavern");
  say("!initiative");
  const music = game.state;
  game = new Game(music);
  game.track("drums").set({ playing: true });
  showTurnOrder(false);
  assert.deepEqual(game.playing(), ["lute"]);
});

test("boss music is fight music too, also after combat music", () => {
  say("!mood tavern");
  say("!mood combat");
  say("!mood boss");
  assert.deepEqual(game.playing(), ["horns"]);
  showTurnOrder(false);
  assert.deepEqual(game.playing(), ["lute"]);
});

test("!initiative keeps the boss music, and the fight ends with the mood from before", () => {
  say("!mood ambiance");
  say("!mood boss");
  say("!initiative");
  assert.deepEqual(game.playing(), ["horns"]);
  say("!end-combat");
  assert.deepEqual(game.playing(), ["rain"]);
});
