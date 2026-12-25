// Runs butler.js against a small stand-in for Roll20's Mod script sandbox.

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { beforeEach, test } = require("node:test");
const vm = require("node:vm");

const SCRIPT = readFileSync(join(__dirname, "butler.js"), "utf8");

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
    this.values = { title: id, playing: false, softstop: false };
  }
  get(name) {
    return this.values[name];
  }
  set(values) {
    Object.assign(this.values, values);
  }
}

let game;

function startGame() {
  const handlers = {};
  const tracks = ["rain", "loose-track", "drums", "horns", "lute"].map((id) => new Track(id));
  const whispers = [];
  const logs = [];
  vm.runInNewContext(SCRIPT, {
    state: {},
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
    logs,
    track,
    say: (content, { type = "api", playerid = "gm" } = {}) =>
      handlers["chat:message"]({ type, playerid, content }),
    finish: (id) => {
      track(id).set({ softstop: true });
      handlers["change:jukeboxtrack:softstop"](track(id));
    },
    playing: () => tracks.filter((t) => t.get("playing") && !t.get("softstop")).map((t) => t.id),
  };
}

beforeEach(() => {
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
