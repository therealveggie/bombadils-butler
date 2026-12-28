// "!initiative" starts the combat music and a new turn order, with a roll for every non-player
// character on the players' map. A monster that was just dragged in joins when its stats have
// loaded. The players add their own rolls.

import { isPlayerCharacter } from "./characters.ts";
import { whisperToGm } from "./chat.ts";
import { enterCombat } from "./mood.ts";

// Monsters from the compendium usually need about 10 seconds.
const CHECK_MS = 1000;
const MAX_CHECKS = 30;

const SHEET_2024 = "dnd2024byroll20";

/** A line in Roll20's turn order. "pr" is the number that Roll20 shows and sorts by. */
interface Turn {
  id: string;
  _pageid: string;
  pr: number;
  custom: string;
}

let statsTimer: ReturnType<typeof setTimeout> | undefined;

export async function initiative(): Promise<void> {
  clearTimeout(statsTimer);
  enterCombat();

  const pageId = Campaign().get("playerpageid");
  // Cleared first, because players may already roll while the sheets are being read.
  Campaign().set({ turnorder: "[]", initiativepage: pageId });

  // Tokens the GM still hides are on another layer, so they don't show up in the turn order.
  const visible = findObjs({ type: "graphic", pageid: pageId, layer: "objects" });
  const tokens = visible.filter(isNonPlayer);
  const loading = tokens.filter(isLoading);
  if (loading.length) {
    whisperToGm(`Waiting for stats to load, then these join the turn order: ${names(loading)}.`);
    waitForStats(loading, pageId, MAX_CHECKS);
  }
  await addRolls(
    tokens.filter((token) => !loading.includes(token)),
    pageId,
  );
}

/** Adds each token when its stats have loaded, unless the turn order is closed before that. */
function waitForStats(tokens: Token[], pageId: string, checks: number): void {
  statsTimer = setTimeout(() => {
    if (Campaign().get("initiativepage") !== pageId) return;
    const remaining = tokens.filter(({ id }) => getObj("graphic", id));
    const loading = remaining.filter(isLoading);
    const loaded = remaining.filter((token) => !loading.includes(token));
    if (loaded.length) void addRolls(loaded, pageId);
    if (!loading.length) return;
    if (checks > 1) {
      waitForStats(loading, pageId, checks - 1);
      return;
    }
    whisperToGm(
      `The stats didn't load, so these are not in the turn order: ${names(loading)}. ` +
        "If a character sheet is empty, delete the character and drag the monster in again.",
    );
  }, CHECK_MS);
}

async function addRolls(tokens: Token[], pageId: string): Promise<void> {
  const rolls = await Promise.all(tokens.map((token) => rollTurn(token, pageId)));
  const others = JSON.parse(Campaign().get("turnorder") || "[]") as Turn[];
  const turns = [...others, ...rolls].sort((a, b) => Number(b.pr) - Number(a.pr));
  Campaign().set({ turnorder: JSON.stringify(turns) });
  log(`Butler: initiative for ${rolls.length} non-player characters`);
}

function names(tokens: Token[]): string {
  const all = tokens.map((token) => getObj("character", token.get("represents"))?.get("name"));
  return [...new Set(all)].join(", ");
}

function isNonPlayer(token: Token): boolean {
  const character = getObj("character", token.get("represents"));
  return !!character && !isPlayerCharacter(character);
}

/**
 * Tells whether a monster on the 2024 sheet has no stats yet. Asked for the bonus now, Roll20 would
 * answer 0 from then on, even when they have loaded.
 */
function isLoading(token: Token): boolean {
  const characterid = token.get("represents");
  if (getObj("character", characterid)?.get("charactersheetname") !== SHEET_2024) return false;
  const [store] = findObjs({ type: "attribute", characterid, name: "store" });
  return !Object.keys(store?.get("current").integrants?.integrants ?? {}).length;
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
