/** Tells whether a player controls the character. The GM's own characters don't count. */
export function isPlayerCharacter(character: Character): boolean {
  // A list of player ids, or "all". The GM may be in it too.
  const controllers = character.get("controlledby").split(",").filter(Boolean);
  return controllers.some((id) => !playerIsGM(id));
}
