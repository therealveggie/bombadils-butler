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

export class Game {
  readonly whispers: string[] = [];
  readonly logs: string[] = [];
  readonly state: Record<string, unknown>;
  private readonly handlers = new Map<string, (event?: unknown) => void>();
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
      randomInteger: () => 1,
      findObjs: () => this.tracks,
      getObj: (_type: string, id: string) => this.tracks.find((track) => track.id === id),
      Campaign: () => ({ get: () => JSON.stringify(PLAYLISTS) }),
    });
    this.emit("ready");
  }

  /** Sends a chat message without waiting for what it starts. */
  say(content: string, sender: Partial<ChatMessage> = {}): void {
    this.emit("chat:message", { type: "api", playerid: "gm", content, ...sender });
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

  private emit(event: string, value?: unknown): void {
    const handler = this.handlers.get(event);
    if (!handler) throw new Error(`Nothing listens to ${event}`);
    handler(value);
  }
}
