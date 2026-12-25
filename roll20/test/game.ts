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
  { n: "boss fight", id: "pl-boss-fight", i: ["horns"] },
  { n: "empty", id: "pl-empty", i: [] },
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

interface Character {
  controlledby?: string;
  /** Stored on the character, as older sheets do. */
  attribute?: string;
  /** Calculated by the sheet, as newer ones do. */
  sheetItem?: number;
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
  private readonly characters = new Map<string, Character>();
  private readonly tokens: FakeObject<TokenProperties>[] = [];
  private readonly pages = [
    { name: "Start", archived: false },
    { name: "Rivendell", archived: false },
    { name: "The Prancing Pony", archived: false },
    { name: "Old Forest", archived: true },
  ].map((page) => new FakeObject(page.name.toLowerCase(), page));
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
      getObj: (type: keyof Roll20Types, id: string) =>
        this.objects(type).find((object) => object.id === id),
      getAttrByName: (id: string) => this.characters.get(id)?.attribute,
      getSheetItem: async (id: string) => this.characters.get(id)?.sheetItem ?? 0,
      Campaign: () => this.campaign,
    });
    this.emit("ready");
  }

  /** Sends a chat message without waiting for what it starts. */
  say(content: string, sender: Partial<ChatMessage> = {}): void {
    this.emit("chat:message", { type: "api", playerid: "gm", content, ...sender });
  }

  /** Puts a character's token on the players' map, or elsewhere. The token has the same id. */
  addToken(id: string, character: Character, place: Partial<TokenProperties> = {}): void {
    this.characters.set(id, character);
    const values = { pageid: "start", layer: "objects", represents: id, ...place };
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

  playing(): string[] {
    return this.tracks
      .filter((track) => track.get("playing") && !track.get("softstop"))
      .map(({ id }) => id);
  }

  volumes(...ids: string[]): number[] {
    return ids.map((id) => this.track(id).get("volume"));
  }

  private objects(type: keyof Roll20Types): FakeObject<Roll20Types[keyof Roll20Types]>[] {
    const characters = [...this.characters].map(
      ([id, { controlledby = "" }]) => new FakeObject(id, { controlledby }),
    );
    return {
      jukeboxtrack: this.tracks,
      graphic: this.tokens,
      page: this.pages,
      character: characters,
    }[type];
  }

  private emit(event: string, value?: unknown): void {
    const handler = this.handlers.get(event);
    if (!handler) throw new Error(`Nothing listens to ${event}`);
    handler(value);
  }
}
