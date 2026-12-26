// A small stand-in for Roll20's Mod script sandbox, running the real bundle.

import { readFileSync } from "node:fs";
import { mock } from "node:test";
import vm from "node:vm";

const SCRIPT = readFileSync(new URL("../dist/butler.js", import.meta.url), "utf8");

const PLAYLISTS = [
  { n: "ambiance", id: "pl-ambiance", i: ["rain"] },
  "loose-track",
  { n: "combat", id: "pl-combat", i: ["drums", "horns"] },
  { n: "tavern", id: "pl-tavern", i: ["lute"] },
  { n: "boss", id: "pl-boss", i: ["horns"] },
  { n: "boss fight", id: "pl-boss-fight", i: ["horns"] },
  { n: "empty", id: "pl-empty", i: [] },
  ...["woods", "mine", "town", "epic", "solemn", "cyberpunk"].map((name) => ({
    n: name,
    id: `pl-${name}`,
    i: ["rain"],
  })),
];

export class FakeObject<Properties extends object> implements Roll20Object<Properties> {
  readonly id: string;
  private readonly values: Properties;

  constructor(id: string, values: Properties) {
    this.id = id;
    this.values = values;
  }

  get<Name extends keyof Properties>(name: Name): Properties[Name] {
    return this.values[name];
  }

  set(values: Partial<Properties>): void {
    Object.assign(this.values, values);
  }
}

/** Node's mocked clock needs small steps to run timers that start other timers. */
export function wait(ms: number): void {
  for (let passed = 0; passed < ms; passed += 100) mock.timers.tick(100);
}

interface CharacterValues {
  controlledby?: string;
  /** The picture of the default token. */
  picture?: string;
  /** Stored on the character, as older sheets do. */
  attribute?: string;
  /** Calculated by the sheet, as newer ones do from their "store" attribute. */
  sheetItem?: number;
}

class FakeCharacter extends FakeObject<CharacterProperties> {
  private readonly defaultToken: string;

  constructor(id: string, { controlledby = "", picture }: CharacterValues) {
    super(id, { name: id, archived: false, controlledby });
    this.defaultToken = picture ? JSON.stringify({ imgsrc: picture }) : "";
  }

  override get(name: never, callback?: (json: string) => void): never {
    if (!callback) return super.get(name);
    callback(this.defaultToken);
    return undefined as never;
  }
}

export class Game {
  readonly whispers: string[] = [];
  readonly logs: string[] = [];
  readonly state: Record<string, unknown>;
  private readonly handlers = new Map<string, (event?: unknown) => void>();
  readonly campaign = new FakeObject<CampaignProperties>("root", {
    jukeboxfolder: JSON.stringify(PLAYLISTS),
    playerpageid: "start",
    playerspecificpages: false,
    turnorder: "",
    initiativepage: false,
  });
  /** What randomInteger returns, in order. After these it returns 1. */
  readonly rolls: number[] = [];
  private readonly characters = new Map<string, CharacterValues>();
  readonly tokens: FakeObject<TokenProperties>[] = [];
  private readonly pages = [
    { name: "Start", archived: false },
    { name: "Rivendell", archived: false },
    { name: "The Prancing Pony", archived: false },
    { name: "Old Forest", archived: true },
  ].map((page) => new FakeObject(page.name.toLowerCase(), { ...page, width: 20, height: 10 }));
  private readonly tracks = ["rain", "loose-track", "drums", "horns", "lute"].map(
    (id) => new FakeObject(id, { title: id, playing: false, softstop: false, volume: 30 }),
  );

  constructor(state: Record<string, unknown> = {}) {
    this.state = state;
    vm.runInNewContext(SCRIPT, {
      state,
      setTimeout,
      clearTimeout,
      log: (text: string) => this.logs.push(text),
      on: (event: string, handler: () => void) => this.handlers.set(event, handler),
      sendChat: (_speaker: string, text: string) => this.whispers.push(text),
      playerIsGM: (id: string) => id === "gm",
      randomInteger: () => this.rolls.shift() ?? 1,
      findObjs: ({ type, ...wanted }: { type: keyof Roll20Types }) =>
        this.objects(type).filter((object) =>
          Object.entries(wanted).every(([name, value]) => object.get(name as never) === value),
        ),
      createObj: (_type: string, values: TokenProperties) => {
        const token = new FakeObject(`token-${this.tokens.length}`, values);
        // With another picture, Roll20 returns nothing but still finds the token later.
        this.tokens.push(token);
        return /^https:\/\/files\.d20\.io\/images\/.*\/thumb\./.test(values.imgsrc)
          ? token
          : undefined;
      },
      getObj: (type: keyof Roll20Types, id: string) =>
        this.objects(type).find((object) => object.id === id),
      getAttrByName: (id: string) => this.characters.get(id)?.attribute,
      getSheetItem: async (id: string) => {
        const bonus = this.characters.get(id)?.sheetItem;
        if (bonus === undefined) throw new Error(`${id} would keep a bonus of 0`);
        return bonus;
      },
      Campaign: () => this.campaign,
    });
    this.emit("ready");
  }

  /** Sends a chat message without waiting for what it starts. */
  say(content: string, sender: Partial<ChatMessage> = {}): void {
    this.emit("chat:message", { type: "api", playerid: "gm", content, ...sender });
  }

  addCharacter(id: string, character: CharacterValues): void {
    this.characters.set(id, character);
  }

  /** Puts a character's token on the players' map, or elsewhere. The token has the same id. */
  addToken(id: string, character: CharacterValues, place: Partial<TokenProperties> = {}): void {
    this.addCharacter(id, character);
    const position = { imgsrc: "", left: 35, top: 35 };
    const values = { pageid: "start", layer: "objects", represents: id, ...position, ...place };
    this.tokens.push(new FakeObject(id, values));
  }

  track(id: string): Track {
    const track = this.tracks.find((candidate) => candidate.id === id);
    if (!track) throw new Error(`No track ${id}`);
    return track;
  }

  finish(id: string): void {
    this.track(id).set({ softstop: true });
    this.emit("change:jukeboxtrack:softstop", this.track(id));
  }

  /** Does what the GM does with the turn order window: false closes it. */
  showTurnOrder(pageId: string | false): void {
    this.campaign.set({ initiativepage: pageId });
    this.emit("change:campaign:initiativepage", this.campaign);
  }

  playing(): string[] {
    return this.tracks
      .filter((track) => track.get("playing") && !track.get("softstop"))
      .map(({ id }) => id);
  }

  volumes(...ids: string[]): number[] {
    return ids.map((id) => this.track(id).get("volume"));
  }

  private objects(type: keyof Roll20Types): FakeObject<Roll20Types[keyof Roll20Types]>[] {
    const characters = [...this.characters].map(([id, values]) => new FakeCharacter(id, values));
    const attributes = [...this.characters]
      .filter(([, { sheetItem }]) => sheetItem !== undefined)
      .map(([id]) => new FakeObject(`store-${id}`, { characterid: id, name: "store" }));
    return {
      jukeboxtrack: this.tracks,
      graphic: this.tokens,
      page: this.pages,
      character: characters,
      attribute: attributes,
    }[type];
  }

  private emit(event: string, value?: unknown): void {
    const handler = this.handlers.get(event);
    if (!handler) throw new Error(`Nothing listens to ${event}`);
    handler(value);
  }
}
