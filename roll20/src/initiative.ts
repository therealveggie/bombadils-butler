// "!initiative" starts the combat music and a new turn order, with a roll for every non-player
// character on the players' map. The players add their own rolls.

import { mood } from "./mood.ts";

/** A line in Roll20's turn order. "pr" is the number that Roll20 shows and sorts by. */
interface Turn {
  id: string;
  _pageid: string;
  pr: number;
  custom: string;
}

export async function initiative(): Promise<void> {
  mood("combat");

  const pageId = Campaign().get("playerpageid");
  // Cleared first, because players may already roll while the sheets are being read.
  Campaign().set({ turnorder: "[]", initiativepage: pageId });

  // Tokens the GM still hides are on another layer, so they don't show up in the turn order.
  const tokens = findObjs({ type: "graphic", pageid: pageId, layer: "objects" });
  const rolls = await Promise.all(
    tokens.filter(isNonPlayer).map((token) => rollTurn(token, pageId)),
  );
  const playerRolls = JSON.parse(Campaign().get("turnorder") || "[]") as Turn[];
  const turns = [...playerRolls, ...rolls].sort((a, b) => Number(b.pr) - Number(a.pr));
  Campaign().set({ turnorder: JSON.stringify(turns) });
  log(`Butler: initiative for ${rolls.length} non-player characters`);
}

function isNonPlayer(token: Token): boolean {
  const character = getObj("character", token.get("represents"));
  if (!character) return false;
  // A list of player ids, or "all". The GM may be in it too.
  const controllers = character.get("controlledby").split(",").filter(Boolean);
  return controllers.every((id) => playerIsGM(id));
}

async function rollTurn(token: Token, pageId: string): Promise<Turn> {
  const bonus = await initiativeBonus(token.get("represents"));
  return { id: token.id, _pageid: pageId, pr: randomInteger(20) + bonus, custom: "" };
}

/** The 2014 sheet stores the bonus as an attribute, and the 2024 sheet only calculates it. */
async function initiativeBonus(characterId: string): Promise<number> {
  const name = "initiative_bonus";
  const bonus = getAttrByName(characterId, name) ?? (await getSheetItem(characterId, name));
  return Number(bonus) || 0;
}
