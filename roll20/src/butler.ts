// The main file: receives chat commands from the GM and hands each one to its own file.

import { endCombat, watchTurnOrder } from "./end-combat.ts";
import { initiative } from "./initiative.ts";
import { map } from "./map.ts";
import { mood, nextSong, resumeMusic } from "./mood.ts";
import { party } from "./party.ts";
import { volume } from "./volume.ts";

/** Gets the text after the command's name, such as "boss fight", and decides what to accept. */
type Command = (text: string) => void | Promise<void>;

// Every command here must also be in bot/commands.json.
const COMMANDS = new Map<string, Command>([
  ["mood", mood],
  ["next-song", nextSong],
  ["volume", volume],
  ["initiative", initiative],
  ["end-combat", endCombat],
  ["map", map],
  ["party", party],
]);

const COMMAND = /^!(\S+)\s*(.*)$/;

on("ready", () => {
  resumeMusic();
  watchTurnOrder();
  on("chat:message", ({ type, playerid, content }) => {
    if (type !== "api" || !playerIsGM(playerid)) return;
    const [, name = "", text = ""] = COMMAND.exec(content.trim()) ?? [];
    COMMANDS.get(name)?.(text);
  });
  log(`Butler: ready for ${[...COMMANDS.keys()].join(", ")}`);
});
