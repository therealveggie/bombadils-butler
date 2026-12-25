// "!map <name>" moves all the players to the map with that name.

import { whisperToGm } from "./chat.ts";

export function map(name: string): void {
  // The name may come from speech, so capitals don't count.
  const wanted = name.toLowerCase();
  const page = findObjs({ type: "page", archived: false }).find(
    (candidate) => candidate.get("name").trim().toLowerCase() === wanted,
  );
  if (!page) {
    whisperToGm(`There is no map called "${name}".`);
    return;
  }
  // Players who were sent to a map of their own come along too.
  Campaign().set({ playerpageid: page.id, playerspecificpages: false });
  log(`Butler: everyone moves to ${page.get("name")}`);
}
