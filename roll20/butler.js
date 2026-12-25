// Roll20 Mod script for Bombadil's Butler: switches the jukebox music on "!mood <playlist>"
// and stops it on "!mood stop".
//
// Roll20's own playJukeboxPlaylist and stopJukeboxPlaylist do nothing in the current jukebox
// (tested December 2026), so this plays a playlist one track at a time, in shuffled order.
// A new mood fades in while the old music fades out.

(() => {
  "use strict";

  const COMMAND = /^!(\S+) (\S+)$/;
  const FADE_MS = 3000;
  const FADE_STEPS = 10;

  // Kept in Roll20's saved state, so the music and any fade go on after the sandbox restarts.
  // "fades" maps a track's id to its normal volume and how many steps it is above silence.
  const saved = () => state.BombadilsButler;
  let fadeTimer = null;

  const whisperToGm = (text) => sendChat("Butler", `/w gm ${text}`, null, { noarchive: true });

  // The jukebox folder also lists loose tracks, as plain ids.
  const playlists = () =>
    JSON.parse(Campaign().get("jukeboxfolder") || "[]").filter((entry) => typeof entry === "object");

  const isPlaying = (track) => track.get("playing") && !track.get("softstop");

  function pickTrack(playlist, previousId) {
    const tracks = playlist.i.map((id) => getObj("jukeboxtrack", id)).filter(Boolean);
    const others = tracks.filter((track) => track.id !== previousId);
    const choices = others.length ? others : tracks;
    return choices[randomInteger(choices.length) - 1];
  }

  function startFade(track, step) {
    saved().fades[track.id] ??= { volume: track.get("volume"), step };
  }

  // Moves every fading track one step: the current track up, all others down.
  function stepFades() {
    const { fades, trackId } = saved();
    for (const [id, fade] of Object.entries(fades)) {
      const track = getObj("jukeboxtrack", id);
      const isCurrent = id === trackId;
      fade.step += isCurrent ? 1 : -1;
      if (track && fade.step > 0 && fade.step < FADE_STEPS) {
        track.set({ volume: Math.round((fade.volume * fade.step) / FADE_STEPS) });
        continue;
      }
      // Stop before restoring the volume, so the old track isn't heard again.
      if (!isCurrent) track?.set({ playing: false, softstop: false });
      track?.set({ volume: fade.volume });
      delete fades[id];
    }
    fadeTimer = Object.keys(fades).length ? setTimeout(stepFades, FADE_MS / FADE_STEPS) : null;
  }

  // Fades to the given track, or to silence without one.
  function fadeTo(track, playlistId = null) {
    findObjs({ type: "jukeboxtrack" })
      .filter((other) => other.id !== track?.id && isPlaying(other))
      .forEach((other) => startFade(other, FADE_STEPS));
    if (track && !isPlaying(track)) {
      startFade(track, 0);
      track.set({ playing: true, softstop: false, volume: 0 });
    }
    Object.assign(saved(), { playlistId, trackId: track?.id ?? null });
    if (!fadeTimer) stepFades();
  }

  function setMood(mood) {
    if (mood === "stop") {
      fadeTo(null);
      return;
    }
    const playlist = playlists().find(({ n: name }) => name === mood);
    const track = playlist && pickTrack(playlist);
    if (!track) {
      whisperToGm(`There is no "${mood}" playlist with music in it.`);
      return;
    }
    const current = getObj("jukeboxtrack", saved().trackId);
    const alreadyOn = saved().playlistId === playlist.id && current && isPlaying(current);
    if (alreadyOn) return;
    fadeTo(track, playlist.id);
    log(`Butler: ${mood} plays "${track.get("title")}"`);
  }

  // Roll20 sets "softstop" when a track reaches its end. The next one starts without a fade.
  function onTrackEnd(track) {
    const { playlistId, trackId } = saved();
    if (track.id !== trackId || !track.get("softstop")) return;
    const playlist = playlists().find(({ id }) => id === playlistId);
    const next = playlist && pickTrack(playlist, trackId);
    if (!next) return;
    track.set({ playing: false, softstop: false });
    next.set({ playing: true, softstop: false });
    saved().trackId = next.id;
    log(`Butler: ${playlist.n} goes on with "${next.get("title")}"`);
  }

  // Every command here must also be in bot/commands.json.
  const COMMANDS = new Map([["mood", setMood]]);

  on("ready", () => {
    state.BombadilsButler = { playlistId: null, trackId: null, fades: {}, ...state.BombadilsButler };
    stepFades();
    on("chat:message", ({ type, playerid, content }) => {
      if (type !== "api" || !playerIsGM(playerid)) return;
      const [, name, value] = COMMAND.exec(content.trim()) ?? [];
      COMMANDS.get(name)?.(value);
    });
    on("change:jukeboxtrack:softstop", onTrackEnd);
    log(`Butler: ready for ${[...COMMANDS.keys()].join(", ")}`);
  });
})();
