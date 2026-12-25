// Runs butler.js against a small stand-in for Roll20's Mod script sandbox.

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { beforeEach, mock, test } = require("node:test");
const vm = require("node:vm");

const SCRIPT = readFileSync(join(__dirname, "butler.js"), "utf8");

const SETTLE_MS = 1000;
const FADE_MS = 3000;
const MOOD_CHANGE_MS = SETTLE_MS + FADE_MS + SETTLE_MS;
const COMMAND_LIST = JSON.parse(readFileSync(join(__dirname, "../bot/commands.json"), "utf8"));

const PLAYLISTS = [
  { n: "ambiance", id: "pl-ambiance", i: ["rain"], s: "s" },
  "loose-track",
  { n: "combat", id: "pl-combat", i: ["drums", "horns"], s: "s" },
  { n: "tavern", id: "pl-tavern", i: ["lute"], s: "s" },
  { n: "boss fight", id: "pl-boss-fight", i: ["horns"], s: "s" },
  { n: "empty", id: "pl-empty", i: [], s: "s" },
];

class Track {
  constructor(id) {
    this.id = id;
    this.values = { title: id, playing: false, softstop: false, volume: 30 };
  }
  get(name) {
    return this.values[name];
  }
  set(values) {
    Object.assign(this.values, values);
  }
}

// Node's mocked clock needs small steps to run timers that start other timers.
function wait(ms) {
  for (let passed = 0; passed < ms; passed += 100) mock.timers.tick(100);
}

let game;

function startGame(state = {}) {
  const handlers = {};
  const tracks = ["rain", "loose-track", "drums", "horns", "lute"].map((id) => new Track(id));
  const whispers = [];
  const logs = [];
  vm.runInNewContext(SCRIPT, {
    state,
    setTimeout,
    clearTimeout,
    log: (text) => logs.push(text),
    on: (event, handler) => (handlers[event] = handler),
    sendChat: (_from, text) => whispers.push(text),
    playerIsGM: (id) => id === "gm",
    randomInteger: () => 1,
    findObjs: () => tracks,
    getObj: (_type, id) => tracks.find((track) => track.id === id),
    Campaign: () => ({ get: () => JSON.stringify(PLAYLISTS) }),
  });
  handlers.ready();

  const track = (id) => tracks.find((candidate) => candidate.id === id);
  return {
    whispers,
    state,
    logs,
    track,
    volumes: (...ids) => ids.map((id) => track(id).get("volume")),
    // Sends a chat message without waiting for the fade it starts.
    start: (content, { type = "api", playerid = "gm" } = {}) =>
      handlers["chat:message"]({ type, playerid, content }),
    say(content, sender) {
      this.start(content, sender);
      wait(MOOD_CHANGE_MS);
    },
    finish: (id) => {
      track(id).set({ softstop: true });
      handlers["change:jukeboxtrack:softstop"](track(id));
    },
    playing: () => tracks.filter((t) => t.get("playing") && !t.get("softstop")).map((t) => t.id),
  };
}

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  game = startGame();
});

for (const [mood, track] of [["combat", "drums"], ["tavern", "lute"], ["ambiance", "rain"], ["boss fight", "horns"]]) {
  test(`!mood ${mood} plays the ${mood} playlist without a chat reply`, () => {
    game.say(`!mood ${mood}`);
    assert.deepEqual(game.playing(), [track]);
    assert.deepEqual(game.whispers, []);
  });
}

test("a new mood stops the previous one", () => {
  game.say("!mood combat");
  game.say("!mood tavern");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("a mood stops music that was started by hand", () => {
  game.track("loose-track").set({ playing: true });
  game.say("!mood tavern");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("!mood stop stops all music, and it stays stopped", () => {
  game.track("loose-track").set({ playing: true });
  game.say("!mood stop");
  assert.deepEqual(game.playing(), []);

  game.say("!mood combat");
  game.say("!mood stop");
  game.finish("drums");
  assert.deepEqual(game.playing(), []);
  assert.deepEqual(game.whispers, []);
});

for (const mood of ["dragons", "combat now", "empty"]) {
  test(`!mood ${mood} leaves the music alone and tells the GM`, () => {
    game.say("!mood tavern");
    game.say(`!mood ${mood}`);
    assert.deepEqual(game.playing(), ["lute"]);
    assert.equal(game.whispers.length, 1);
    assert.match(game.whispers[0], new RegExp(`^/w gm .*${mood}`));
  });
}

test("repeating the current mood doesn't change the track", () => {
  game.say("!mood combat");
  game.finish("drums");
  game.say("!mood combat");
  assert.deepEqual(game.playing(), ["horns"]);
});

test("the playlist goes on to another track when one ends", () => {
  game.say("!mood combat");
  game.finish("drums");
  assert.deepEqual(game.playing(), ["horns"]);
});

test("a playlist with one track plays it again", () => {
  game.say("!mood tavern");
  game.finish("lute");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("the end of someone else's track changes nothing", () => {
  game.say("!mood tavern");
  game.finish("drums");
  assert.deepEqual(game.playing(), ["lute"]);
});

test("players and ordinary chat can't change the music", () => {
  game.say("!mood combat", { playerid: "player" });
  game.say("!mood combat", { type: "general" });
  game.say("!moody combat");
  assert.deepEqual(game.playing(), []);
  assert.deepEqual(game.whispers, []);
});

test("the old music fades out while the new music fades in", () => {
  game.say("!mood combat");
  game.start("!mood tavern");
  wait(SETTLE_MS + FADE_MS / 2);
  assert.deepEqual(game.playing(), ["drums", "lute"]);
  const [old, current] = game.volumes("drums", "lute");
  assert.ok(old > 0 && old < 30 && current > 0 && current < 30, `${old} and ${current}`);

  wait(FADE_MS / 2);
  assert.deepEqual(game.playing(), ["lute"]);
  assert.deepEqual(game.volumes("drums", "lute"), [0, 30]);

  wait(SETTLE_MS);
  assert.deepEqual(game.volumes("drums", "lute"), [30, 30]);
});

test("a mood change in the middle of a fade ends with one track at its own volume", () => {
  game.say("!mood combat");
  game.start("!mood tavern");
  wait(SETTLE_MS + FADE_MS / 2);
  game.start("!mood combat");
  wait(SETTLE_MS + FADE_MS / 3);
  game.say("!mood ambiance");
  assert.deepEqual(game.playing(), ["rain"]);
  assert.deepEqual(game.volumes("drums", "horns", "lute", "rain"), [30, 30, 30, 30]);
});

test("a fade that was cut off by a sandbox restart is finished", () => {
  game = startGame({
    BombadilsButler: {
      playlistId: "pl-tavern",
      trackId: "lute",
      fades: { lute: { volume: 40, step: 4 }, drums: { volume: 50, step: 6 } },
    },
  });
  wait(MOOD_CHANGE_MS);
  assert.deepEqual(game.volumes("lute", "drums"), [40, 50]);
  assert.equal(Object.keys(game.state.BombadilsButler.fades).length, 0);
});

test("the script handles the same commands as the bot's command list", () => {
  const listed = COMMAND_LIST.commands.map(({ name }) => name);
  assert.equal(game.logs[0], `Butler: ready for ${listed.join(", ")}`);
});

test("the script knows every mood in the bot's command list, including stop", () => {
  const { values } = COMMAND_LIST.commands.find(({ name }) => name === "mood").parameter;
  const moods = values.map(({ value }) => value);
  assert.ok(moods.includes("stop"));
  for (const mood of moods) game.say(`!mood ${mood}`);
  assert.deepEqual(game.whispers, []);
});
