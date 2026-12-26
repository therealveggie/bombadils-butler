// "!volume up" and "!volume down" make all jukebox music louder or quieter.

import { whisperToGm } from "./chat.ts";
import { changeVolumes } from "./mood.ts";

// One step is easy to hear, and as big at a low volume as at a high one.
const STEP = 1.5;
const LOUDEST = 100;

export function volume(direction: string): void {
  switch (direction) {
    case "up":
      changeVolumes((level) => Math.min(LOUDEST, Math.round(level * STEP)));
      break;
    case "down":
      // Not down to 0, because "up" couldn't bring it back from there.
      changeVolumes((level) => Math.min(level, Math.max(1, Math.round(level / STEP))));
      break;
    default:
      whisperToGm('Use "!volume up" or "!volume down".');
      return;
  }
  log(`Butler: volume ${direction}`);
}
