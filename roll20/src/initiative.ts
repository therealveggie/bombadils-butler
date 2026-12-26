// "!initiative" starts the combat music and a new turn order, with a roll for every non-player
// character on the players' map. The players add their own rolls.

import { isPlayerCharacter } from "./characters.ts";
import { whisperToGm } from "./chat.ts";
import { enterCombat } from "./mood.ts";

const BONUS = "initiative_bonus";

/** A line in Roll20's turn order. "pr" is the number that Roll20 shows and sorts by. */
interface Turn {
  id: string;
  _pageid: string;
  pr: number;
  custom: string;
}

export async function initiative(): Promise<void> {
  enterCombat();

  const pageId = Campaign().get("playerpageid");
  // Cleared first, because players may already roll while the sheets are being read.
  Campaign().set({ turnorder: "[]", initiativepage: pageId });

  // Tokens the GM still hides are on another layer, so they don't show up in the turn order.
  const tokens = findObjs({ type: "graphic", pageid: pageId, layer: "objects" });
  const fighters = tokens.filter(isNonPlayer);
  const rolls = await Promise.all(fighters.map((token) => rollTurn(token, pageId)));
  const playerRolls = JSON.parse(Campaign().get("turnorder") || "[]") as Turn[];
  const turns = [...playerRolls, ...rolls].sort((a, b) => Number(b.pr) - Number(a.pr));
  Campaign().set({ turnorder: JSON.stringify(turns) });
  askForMissingStats(fighters.map((token) => token.get("represents")));
  log(`Butler: initiative for ${rolls.length} non-player characters`);
}

function isNonPlayer(token: Token): boolean {
  const character = getObj("character", token.get("represents"));
  return !!character && !isPlayerCharacter(character);
}

async function rollTurn(token: Token, pageId: string): Promise<Turn> {
  const bonus = await initiativeBonus(token.get("represents"));
  return { id: token.id, _pageid: pageId, pr: randomInteger(20) + bonus, custom: "" };
}

/** The 2014 sheet stores the bonus as an attribute, and the 2024 sheet only calculates it. */
async function initiativeBonus(characterId: string): Promise<number> {
  // Asking the 2024 sheet too early makes Roll20 answer 0 from then on, even with stats.
  if (!hasStats(characterId)) return 0;
  const bonus = getAttrByName(characterId, BONUS) ?? (await getSheetItem(characterId, BONUS));
  return Number(bonus) || 0;
}

/**
 * A monster from the compendium gets its stats about 10 seconds after its sheet opens, and never
 * when the sheet is closed before that. The 2024 sheet keeps them in the attribute "store".
 */
function hasStats(characterId: string): boolean {
  return (
    getAttrByName(characterId, BONUS) !== undefined ||
    findObjs({ type: "attribute", characterid: characterId, name: "store" }).length > 0
  );
}

function askForMissingStats(characterIds: string[]): void {
  const missing = [...new Set(characterIds)].filter((id) => !hasStats(id));
  if (!missing.length) return;
  const names = missing.map((id) => getObj("character", id)?.get("name")).join(", ");
  whisperToGm(
    `These have no stats yet, so they rolled without a bonus: ${names}. ` +
      "Keep the character sheet open until the stats show, then use !initiative again. " +
      "If the sheet stays empty, delete the character and drag the monster in again.",
  );
}
