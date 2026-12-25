// "!initiative" starts the combat music and rolls everyone on the players' map into a new turn
// order.

import { whisperToGm } from "./chat.ts";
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
  // Tokens the GM still hides are on another layer, so they don't show up in the turn order.
  const tokens = findObjs({ type: "graphic", pageid: pageId, layer: "objects" }).filter((token) =>
    token.get("represents"),
  );
  if (!tokens.length) {
    whisperToGm("The players' map has no character tokens for the turn order.");
    return;
  }
  const turns = await Promise.all(tokens.map((token) => rollTurn(token, pageId)));
  turns.sort((a, b) => b.pr - a.pr);
  Campaign().set({ turnorder: JSON.stringify(turns), initiativepage: pageId });
  log(`Butler: initiative for ${turns.length}`);
}

async function rollTurn(token: Token, pageId: string): Promise<Turn> {
  const bonus = await initiativeBonus(token.get("represents"));
  return { id: token.id, _pageid: pageId, pr: randomInteger(20) + bonus, custom: "" };
}

/** Older sheets store the bonus as an attribute, and newer ones only calculate it. */
async function initiativeBonus(characterId: string): Promise<number> {
  const name = "initiative_bonus";
  const bonus = getAttrByName(characterId, name) ?? (await getSheetItem(characterId, name));
  return Number(bonus) || 0;
}
