// "!party" puts the token of every player's character on the players' map, in a row in the middle.
// Characters that already have a token there stay where they are.

import { isPlayerCharacter } from "./characters.ts";
import { whisperToGm } from "./chat.ts";

// The size of a square on every map, in pixels.
const SQUARE = 70;

// Scripts can only use pictures that someone uploaded, not those from the marketplace. Trying it
// anyway leaves a token that only the script can see.
const UPLOADED_PICTURE = /files\.d20\.io\/images\//;

export async function party(): Promise<void> {
  const characters = findObjs({ type: "character", archived: false }).filter(isPlayerCharacter);
  if (!characters.length) {
    whisperToGm("No characters are controlled by players.");
    return;
  }
  const page = getObj("page", Campaign().get("playerpageid"));
  if (!page) return;

  const absent = characters.filter(
    ({ id }) => !findObjs({ type: "graphic", pageid: page.id, represents: id }).length,
  );
  const defaultTokens = await Promise.all(absent.map(defaultToken));
  const firstColumn = Math.floor((page.get("width") - absent.length) / 2);
  const row = Math.floor(page.get("height") / 2);
  const failed = absent.filter((character, index) => {
    const token = defaultTokens[index];
    const placed =
      token &&
      UPLOADED_PICTURE.test(token.imgsrc) &&
      createObj("graphic", {
        ...token,
        // Roll20 only lets scripts use the smallest size of a picture.
        imgsrc: token.imgsrc.replace(/\/(max|original|med)\.(?=\w+(\?|$))/, "/thumb."),
        pageid: page.id,
        layer: "objects",
        represents: character.id,
        left: (firstColumn + index + 0.5) * SQUARE,
        top: (row + 0.5) * SQUARE,
      });
    return !placed;
  });
  if (failed.length) {
    const names = failed.map((character) => character.get("name")).join(", ");
    whisperToGm(`Give these characters a default token with a picture from your library: ${names}.`);
  }
  log(`Butler: ${absent.length - failed.length} characters join ${page.get("name")}`);
}

/** The token that Roll20 makes when the character is dragged to a map, if it has one. */
async function defaultToken(character: Character): Promise<TokenProperties | null> {
  const json = await new Promise<string>((resolve) => character.get("_defaulttoken", resolve));
  return JSON.parse(json || "null") as TokenProperties | null;
}
