// The parts of Roll20's Mod script API that the Butler uses.

interface Roll20Object<Properties> {
  readonly id: string;
  get<Name extends keyof Properties>(name: Name): Properties[Name];
  set(values: Partial<Properties>): void;
}

interface TrackProperties {
  title: string;
  playing: boolean;
  softstop: boolean;
  volume: number;
}

type Track = Roll20Object<TrackProperties>;

interface TokenProperties {
  pageid: string;
  layer: string;
  /** The id of the token's character, or nothing. */
  represents: string;
}

type Token = Roll20Object<TokenProperties>;

interface PageProperties {
  name: string;
  archived: boolean;
}

interface CharacterProperties {
  /** The ids of the players who control it, separated by commas, or "all". */
  controlledby: string;
}

interface CampaignProperties {
  jukeboxfolder: string;
  /** The page that the players see. */
  playerpageid: string;
  /** The pages of players who see another one, by player id, or false when there are none. */
  playerspecificpages: Record<string, string> | false;
  turnorder: string;
  /** The page whose turn order is open, or false when it's closed. */
  initiativepage: string | false;
}

interface Roll20Types {
  jukeboxtrack: TrackProperties;
  graphic: TokenProperties;
  page: PageProperties;
  character: CharacterProperties;
}

interface ChatMessage {
  type: string;
  playerid: string;
  content: string;
}

declare const state: Record<string, unknown>;

declare function Campaign(): Roll20Object<CampaignProperties>;
declare function findObjs<Type extends keyof Roll20Types>(
  query: { type: Type } & Partial<Roll20Types[Type]>,
): Roll20Object<Roll20Types[Type]>[];
declare function getAttrByName(characterId: string, name: string): string | undefined;
declare function getObj<Type extends keyof Roll20Types>(
  type: Type,
  id: string,
): Roll20Object<Roll20Types[Type]> | undefined;
declare function getSheetItem(characterId: string, name: string): Promise<string | number>;
declare function log(message: string): void;
declare function on(event: "ready", handler: () => void): void;
declare function on(event: "chat:message", handler: (message: ChatMessage) => void): void;
declare function on(event: "change:jukeboxtrack:softstop", handler: (track: Track) => void): void;
declare function playerIsGM(playerId: string): boolean;
declare function randomInteger(max: number): number;
declare function sendChat(
  speaker: string,
  text: string,
  callback: null,
  options: { noarchive: boolean },
): void;
