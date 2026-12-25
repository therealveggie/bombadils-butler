import type { Music } from "./mood.ts";

/** What the script remembers when the sandbox restarts, with a section for each feature. */
interface SavedState {
  music?: Music;
}

/** The Butler's part of Roll20's state, which all scripts in the game share. */
export function savedState(): SavedState {
  return (state.BombadilsButler ??= {}) as SavedState;
}
