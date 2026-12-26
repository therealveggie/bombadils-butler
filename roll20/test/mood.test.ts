import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";

import { Game, wait } from "./game.ts";

const SETTLE_MS = 1000;
const FADE_MS = 3000;

let game: Game;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  game = new Game();
});

/** Sends a mood command and waits until its fade is over. */
function changeMood(command: string): void {
  game.say(command);
  wait(SETTLE_MS + FADE_MS + SETTLE_MS);
}

for (const [mood, track] of [
  ["combat", "drums"],
  ["tavern", "lute"],
  ["ambiance", "rain"],
  ["boss fight", "horns"],
]) {
  test(`!mood ${mood} plays the ${mood} playlist without a chat reply`, () => {
    changeMood(`!mood ${mood}`);
    assert.deepEqual(game.playing(), [track]);
    assert.deepEqual(game.whispers, []);
  });
}

test("a new mood stops the previous one", () => {
  changeMood("!mood combat");
  changeMood("!mood tavern");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("a mood stops music that was started by hand", () => {
  game.track("loose-track").set({ playing: true });
  changeMood("!mood tavern");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("!mood stop stops all music, and it stays stopped", () => {
  game.track("loose-track").set({ playing: true });
  changeMood("!mood stop");
  assert.deepEqual(game.playing(), []);

  changeMood("!mood combat");
  changeMood("!mood stop");
  game.finish("drums");
  assert.deepEqual(game.playing(), []);
  assert.deepEqual(game.whispers, []);
});

for (const mood of ["dragons", "combat now", "empty"]) {
  test(`!mood ${mood} leaves the music alone and tells the GM`, () => {
    changeMood("!mood tavern");
    changeMood(`!mood ${mood}`);
    assert.deepEqual(game.playing(), ["lute"]);
    assert.equal(game.whispers.length, 1);
    assert.match(game.whispers[0] ?? "", new RegExp(`^/w gm .*${mood}`));
  });
}

test("repeating the current mood doesn't change the track", () => {
  changeMood("!mood combat");
  game.finish("drums");
  changeMood("!mood combat");
  assert.deepEqual(game.playing(), ["horns"]);
});

test("the playlist goes on to another track when one ends", () => {
  changeMood("!mood combat");
  game.finish("drums");
  assert.deepEqual(game.playing(), ["horns"]);
});

test("a playlist with one track plays it again", () => {
  changeMood("!mood tavern");
  game.finish("lute");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("the end of someone else's track changes nothing", () => {
  changeMood("!mood tavern");
  game.finish("drums");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("the old music fades out while the new music fades in", () => {
  changeMood("!mood combat");
  game.say("!mood tavern");
  wait(SETTLE_MS + FADE_MS / 2);
  assert.deepEqual(game.playing(), ["drums", "lute"]);
  const [old = 0, current = 0] = game.volumes("drums", "lute");
  assert.ok(old > 0 && old < 30 && current > 0 && current < 30, `${old} and ${current}`);

  wait(FADE_MS / 2);
  assert.deepEqual(game.playing(), ["lute"]);
  assert.deepEqual(game.volumes("drums", "lute"), [0, 30]);

  wait(SETTLE_MS);
  assert.deepEqual(game.volumes("drums", "lute"), [30, 30]);
});

test("a mood change in the middle of a fade ends with one track at its own volume", () => {
  changeMood("!mood combat");
  game.say("!mood tavern");
  wait(SETTLE_MS + FADE_MS / 2);
  game.say("!mood combat");
  wait(SETTLE_MS + FADE_MS / 3);
  changeMood("!mood ambiance");
  assert.deepEqual(game.playing(), ["rain"]);
  assert.deepEqual(game.volumes("drums", "horns", "lute", "rain"), [30, 30, 30, 30]);
});

test("a mood that is replaced before its music fades in doesn't keep playing", () => {
  changeMood("!mood tavern");
  game.say("!mood combat");
  wait(SETTLE_MS / 2);
  changeMood("!mood tavern");
  assert.deepEqual(game.playing(), ["lute"]);
  assert.deepEqual(game.volumes("drums", "lute"), [30, 30]);
});

for (const ms of [0, 500, 1500, 3000, 4500]) {
  test(`!mood stop ends all music ${ms} ms into a mood change, and it stays stopped`, () => {
    changeMood("!mood combat");
    game.track("loose-track").set({ playing: true });
    game.say("!mood tavern");
    wait(ms);
    changeMood("!mood stop");
    assert.deepEqual(game.playing(), []);
    assert.deepEqual(game.volumes("drums", "lute", "loose-track"), [30, 30, 30]);
  });
}

test("three moods at once, as after a slow start of the sandbox, leave only the last", () => {
  game.say("!mood ambiance");
  game.say("!mood tavern");
  changeMood("!mood ambiance");
  assert.deepEqual(game.playing(), ["rain"]);
});

test("a fade that was cut off by a sandbox restart is finished", () => {
  const music = {
    playlistId: "pl-tavern",
    trackId: "lute",
    fades: { lute: { volume: 40, step: 4 }, drums: { volume: 50, step: 6 } },
  };
  game = new Game({ BombadilsButler: { music } });
  wait(SETTLE_MS + FADE_MS + SETTLE_MS);
  assert.deepEqual(game.volumes("lute", "drums"), [40, 50]);
  assert.equal(Object.keys(music.fades).length, 0);
});

test("!next-song fades to another song of the same playlist, and never to the same one", () => {
  changeMood("!mood combat");
  for (const expected of ["horns", "drums", "horns"]) {
    changeMood("!next-song");
    assert.deepEqual(game.playing(), [expected]);
  }
  assert.deepEqual(game.volumes("drums", "horns"), [30, 30]);
  assert.deepEqual(game.whispers, []);
});

test("skipping twice in a row leaves one song", () => {
  changeMood("!mood combat");
  game.say("!next-song");
  changeMood("!next-song");
  assert.deepEqual(game.playing(), ["drums"]);
  assert.deepEqual(game.volumes("drums", "horns"), [30, 30]);
});

test("the playlist goes on after a skipped song", () => {
  changeMood("!mood combat");
  changeMood("!next-song");
  game.finish("horns");
  assert.deepEqual(game.playing(), ["drums"]);
});

test("!next-song without another song only whispers", () => {
  changeMood("!next-song");
  assert.deepEqual(game.playing(), []);
  changeMood("!mood tavern");
  changeMood("!next-song");
  assert.deepEqual(game.playing(), ["lute"]);
  assert.equal(game.whispers.length, 2);
});
