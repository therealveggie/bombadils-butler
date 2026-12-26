import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";

import { Game, wait } from "./game.ts";

const MOOD_CHANGE_MS = 5000;
const TRACKS = ["rain", "loose-track", "drums", "horns", "lute"];

let game: Game;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  game = new Game();
});

test("up and down change every track, so later music has the same level", () => {
  game.say("!volume down");
  assert.deepEqual(game.volumes(...TRACKS), [20, 20, 20, 20, 20]);
  game.say("!volume up");
  game.say("!volume up");
  assert.deepEqual(game.volumes(...TRACKS), [45, 45, 45, 45, 45]);
  assert.deepEqual(game.whispers, []);
});

test("the volume doesn't start or stop music", () => {
  game.say("!mood tavern");
  wait(MOOD_CHANGE_MS);
  game.say("!volume up");
  assert.deepEqual(game.playing(), ["lute"]);
  game.say("!mood stop");
  wait(MOOD_CHANGE_MS);
  game.say("!volume up");
  assert.deepEqual(game.playing(), []);
});

test("the volume stays between 1 and 100, and up works again after many downs", () => {
  for (let step = 0; step < 20; step++) game.say("!volume up");
  assert.deepEqual(game.volumes("lute"), [100]);
  for (let step = 0; step < 20; step++) game.say("!volume down");
  assert.deepEqual(game.volumes("lute"), [1]);
  game.say("!volume up");
  assert.deepEqual(game.volumes("lute"), [2]);
});

test("a track that was muted by hand stays muted", () => {
  game.track("rain").set({ volume: 0 });
  game.say("!volume up");
  game.say("!volume down");
  assert.deepEqual(game.volumes("rain"), [0]);
});

for (const ms of [0, 500, 1500, 3000, 4500]) {
  test(`a new volume ${ms} ms into a mood change doesn't disturb the fade`, () => {
    game.say("!mood combat");
    wait(MOOD_CHANGE_MS);
    game.say("!mood tavern");
    wait(ms);
    const before = game.volumes(...TRACKS);
    game.say("!volume down");
    // A change now would make Roll20 start the new music later.
    assert.deepEqual(game.volumes(...TRACKS), before);
    wait(MOOD_CHANGE_MS);
    assert.deepEqual(game.playing(), ["lute"]);
    assert.deepEqual(game.volumes(...TRACKS), [20, 20, 20, 20, 20]);
  });
}

test("anything else gets a whisper", () => {
  game.say("!volume 50");
  assert.equal(game.whispers.length, 1);
  assert.deepEqual(game.volumes("lute"), [30]);
});
