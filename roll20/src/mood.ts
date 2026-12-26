// "!mood <playlist>" fades to that jukebox playlist, and "!mood stop" fades to silence.
// "!next-song" fades to another track of the same playlist.
//
// Roll20's own playJukeboxPlaylist and stopJukeboxPlaylist do nothing in the current jukebox
// (tested December 2026), so this plays a playlist one track at a time, in shuffled order.

import { whisperToGm } from "./chat.ts";
import { savedState } from "./saved-state.ts";

/** A playlist as the jukebox folder stores it: name, id and track ids. */
interface Playlist {
  n: string;
  id: string;
  i: string[];
}

interface Fade {
  /** The track's normal volume, put back after the fade. */
  volume: number;
  /** How many steps the track is above silence. */
  step: number;
}

/** Saved, so that the music and any fade go on after the sandbox restarts. */
export interface Music {
  playlistId: string | null;
  trackId: string | null;
  /** The playlist from before the fight, or null for silence. */
  beforeCombat?: string | null;
  /** The tracks that are fading in or out, by id. */
  fades: Record<string, Fade>;
}

const COMBAT = "combat";
/** The playlists for fights. When the fight ends, the mood from before it comes back. */
const FIGHT_MOODS = new Set([COMBAT, "boss"]);
const FADE_STEPS = 10;
const STEP_MS = 300;
// Roll20 only starts and stops sounds once the jukebox has had no changes for half a second.
const SETTLE_MS = 1000;

let fadeTimer: NodeJS.Timeout | undefined;

function savedMusic(): Music {
  return (savedState().music ??= { playlistId: null, trackId: null, fades: {} });
}

export function resumeMusic(): void {
  on("change:jukeboxtrack:softstop", onTrackEnd);
  stepFades();
}

export function mood(name: string): void {
  if (name === "stop") {
    fadeTo(null, null);
    return;
  }
  const playlist = playlists().find(({ n }) => n === name);
  const track = playlist && pickTrack(playlist);
  if (!track) {
    whisperToGm(`There is no "${name}" playlist with music in it.`);
    return;
  }
  if (isOn(playlist)) return;
  if (FIGHT_MOODS.has(name) && !isFightMusicOn()) {
    savedMusic().beforeCombat = playlists().find(isOn)?.id ?? null;
  }
  fadeTo(track, playlist.id);
  log(`Butler: ${name} plays "${track.get("title")}"`);
}

export function nextSong(): void {
  const playlist = playlists().find(isOn);
  if (!playlist) {
    whisperToGm("No playlist is on.");
    return;
  }
  const { trackId } = savedMusic();
  const track = pickTrack(playlist, trackId);
  if (!track || track.id === trackId) {
    whisperToGm(`There is no other song in "${playlist.n}".`);
    return;
  }
  fadeTo(track, playlist.id);
  log(`Butler: ${playlist.n} skips to "${track.get("title")}"`);
}

/** Starts the combat music, unless the fight has its own music already. */
export function enterCombat(): void {
  if (!isFightMusicOn()) mood(COMBAT);
}

/** Goes back to the mood from before the fight, unless another one was picked since. */
export function leaveCombat(): void {
  if (!isFightMusicOn()) return;
  const before = playlists().find(({ id }) => id === savedMusic().beforeCombat);
  mood(before?.n ?? "stop");
}

/** Changes the normal volume of every track. A fade that is going on works towards the new one. */
export function changeVolumes(change: (volume: number) => number): void {
  const { fades, trackId } = savedMusic();
  const fading = Object.keys(fades).length > 0;
  for (const track of findObjs({ type: "jukeboxtrack" })) {
    const fade = startFade(track, track.id === trackId ? FADE_STEPS : 0);
    fade.volume = change(fade.volume);
  }
  // Otherwise the fade does it at its end, because a change now would delay the new music.
  if (!fading) restoreVolumes();
}

function playlists(): Playlist[] {
  // The jukebox folder also lists loose tracks, as plain ids.
  const folder = JSON.parse(Campaign().get("jukeboxfolder") || "[]") as (Playlist | string)[];
  return folder.filter((entry) => typeof entry === "object");
}

function isFightMusicOn(): boolean {
  return playlists().some((playlist) => FIGHT_MOODS.has(playlist.n) && isOn(playlist));
}

function pickTrack(playlist: Playlist, previousId?: string | null): Track | undefined {
  const tracks = playlist.i.flatMap((id) => getObj("jukeboxtrack", id) ?? []);
  const others = tracks.filter(({ id }) => id !== previousId);
  const choices = others.length ? others : tracks;
  return choices[randomInteger(choices.length) - 1];
}

function isPlaying(track: Track): boolean {
  return track.get("playing") && !track.get("softstop");
}

function isOn(playlist: Playlist): boolean {
  const { playlistId, trackId } = savedMusic();
  const track = trackId && getObj("jukeboxtrack", trackId);
  return playlistId === playlist.id && !!track && isPlaying(track);
}

/** Fades to the given track, or to silence without one. */
function fadeTo(track: Track | null, playlistId: string | null): void {
  for (const other of findObjs({ type: "jukeboxtrack" })) {
    if (other.id === track?.id || !isPlaying(other)) continue;
    const { step } = startFade(other, FADE_STEPS);
    // Started a moment ago and still silent, so there is nothing to fade out.
    if (step === 0) other.set({ playing: false, softstop: false });
  }
  if (track && !isPlaying(track)) {
    startFade(track, 0);
    track.set({ playing: true, softstop: false, volume: 0 });
  }
  Object.assign(savedMusic(), { playlistId, trackId: track?.id ?? null });
  clearTimeout(fadeTimer);
  fadeTimer = setTimeout(stepFades, SETTLE_MS);
}

function startFade(track: Track, step: number): Fade {
  return (savedMusic().fades[track.id] ??= { volume: track.get("volume"), step });
}

/** Moves every fading track one step: the current track up, all others down to a stop. */
function stepFades(): void {
  const { fades, trackId } = savedMusic();
  const target = (id: string) => (id === trackId ? FADE_STEPS : 0);
  const moving = () => Object.entries(fades).filter(([id, { step }]) => step !== target(id));

  if (!moving().length) {
    restoreVolumes();
    return;
  }
  for (const [id, fade] of moving()) {
    fade.step += Math.sign(target(id) - fade.step);
    const track = getObj("jukeboxtrack", id);
    track?.set({ volume: Math.round((fade.volume * fade.step) / FADE_STEPS) });
    if (fade.step === 0) track?.set({ playing: false, softstop: false });
  }
  fadeTimer = setTimeout(stepFades, moving().length ? STEP_MS : SETTLE_MS);
}

/** Only safe once the old music has really stopped, or it would be heard again. */
function restoreVolumes(): void {
  for (const [id, { volume }] of Object.entries(savedMusic().fades)) {
    getObj("jukeboxtrack", id)?.set({ volume });
  }
  savedMusic().fades = {};
}

/** Goes on to the next track, without a fade. Roll20 sets "softstop" when a track ends. */
function onTrackEnd(track: Track): void {
  const { playlistId, trackId } = savedMusic();
  if (track.id !== trackId || !track.get("softstop")) return;
  const playlist = playlists().find(({ id }) => id === playlistId);
  const next = playlist && pickTrack(playlist, trackId);
  if (!next) return;
  track.set({ playing: false, softstop: false });
  next.set({ playing: true, softstop: false });
  savedMusic().trackId = next.id;
  log(`Butler: ${playlist.n} goes on with "${next.get("title")}"`);
}
