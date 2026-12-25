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

interface CampaignProperties {
  jukeboxfolder: string;
}

interface Roll20Types {
  jukeboxtrack: Track;
}

interface ChatMessage {
  type: string;
  playerid: string;
  content: string;
}

declare const state: Record<string, unknown>;

declare function Campaign(): Roll20Object<CampaignProperties>;
declare function findObjs<Type extends keyof Roll20Types>(query: { type: Type }): Roll20Types[Type][];
declare function getObj<Type extends keyof Roll20Types>(
  type: Type,
  id: string,
): Roll20Types[Type] | undefined;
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
