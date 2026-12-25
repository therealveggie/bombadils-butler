// "!end-combat" closes the turn order and ends the combat music. Closing the turn order by hand
// ends the music too.

import { leaveCombat } from "./mood.ts";

export function endCombat(): void {
  Campaign().set({ initiativepage: false });
  leaveCombat();
}

export function watchTurnOrder(): void {
  on("change:campaign:initiativepage", (campaign) => {
    if (!campaign.get("initiativepage")) leaveCombat();
  });
}
