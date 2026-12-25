import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, mock, test } from "node:test";

import { Game } from "./game.ts";

interface CommandList {
  commands: { name: string; parameter?: { values: { value: string }[] } }[];
}

const COMMAND_LIST = JSON.parse(
  readFileSync(new URL("../../bot/commands.json", import.meta.url), "utf8"),
) as CommandList;

let game: Game;

beforeEach(() => {
  mock.timers.reset();
  mock.timers.enable({ apis: ["setTimeout"] });
  game = new Game();
});

test("players and ordinary chat can't use the commands", () => {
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
  const mood = COMMAND_LIST.commands.find(({ name }) => name === "mood");
  const moods = mood?.parameter?.values.map(({ value }) => value) ?? [];
  assert.ok(moods.includes("stop"));
  for (const name of moods) game.say(`!mood ${name}`);
  assert.deepEqual(game.whispers, []);
});
