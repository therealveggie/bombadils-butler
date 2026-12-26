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
  imgsrc: string;
  /** The middle of the token, in pixels from the map's top left corner. */
  left: number;
  top: number;
}

type Token = Roll20Object<TokenProperties>;

interface PageProperties {
  name: string;
  /** In squares, just like the height. */
  width: number;
  height: number;
  archived: boolean;
}

interface CharacterProperties {
  name: string;
  archived: boolean;
  /** The ids of the players who control it, separated by commas, or "all". */
  controlledby: string;
  /** The name of its character sheet, or nothing if it never had one. */
  charactersheetname: string;
}

interface Character extends Roll20Object<CharacterProperties> {
  get<Name extends keyof CharacterProperties>(name: Name): CharacterProperties[Name];
  /** Large fields come through a callback. This one is JSON, or empty. */
  get(name: "_defaulttoken", callback: (json: string) => void): void;
}

interface AttributeProperties {
  characterid: string;
  name: string;
  /** The 2024 sheet keeps everything in "store", with each stat as an integrant. */
  current: { integrants?: { integrants?: Record<string, unknown> } };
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
  attribute: AttributeProperties;
}

interface Roll20Objects {
  jukeboxtrack: Track;
  graphic: Token;
  page: Roll20Object<PageProperties>;
  character: Character;
  attribute: Roll20Object<AttributeProperties>;
}

interface ChatMessage {
  type: string;
  playerid: string;
  content: string;
}

declare const state: Record<string, unknown>;

declare function Campaign(): Roll20Object<CampaignProperties>;
/** Gives nothing when Roll20 refuses, such as for a picture outside the GM's library. */
declare function createObj(type: "graphic", values: TokenProperties): Token | undefined;
declare function findObjs<Type extends keyof Roll20Types>(
  query: { type: Type } & Partial<Roll20Types[Type]>,
): Roll20Objects[Type][];
declare function getAttrByName(characterId: string, name: string): string | undefined;
declare function getObj<Type extends keyof Roll20Types>(
  type: Type,
  id: string,
): Roll20Objects[Type] | undefined;
declare function getSheetItem(characterId: string, name: string): Promise<string | number>;
declare function log(message: string): void;
declare function on(event: "ready", handler: () => void): void;
declare function on(event: "chat:message", handler: (message: ChatMessage) => void): void;
declare function on(event: "change:jukeboxtrack:softstop", handler: (track: Track) => void): void;
declare function on(
  event: "change:campaign:initiativepage",
  handler: (campaign: Roll20Object<CampaignProperties>) => void,
): void;
declare function playerIsGM(playerId: string): boolean;
declare function randomInteger(max: number): number;
declare function sendChat(
  speaker: string,
  text: string,
  callback: null,
  options: { noarchive: boolean },
): void;
