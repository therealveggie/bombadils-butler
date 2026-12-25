// Roll20 Mod script for Bombadil's Butler: switches the jukebox music on "!mood <playlist>"
// and stops it on "!mood stop".
//
// Roll20's own playJukeboxPlaylist and stopJukeboxPlaylist do nothing in the current jukebox
// (tested December 2026), so this plays a playlist one track at a time, in shuffled order.

(() => {
  "use strict";

  // The command's name, then everything after it, such as "mood" and "boss fight".
  const COMMAND = /^!(\S+)\s*(.*)$/;

  const whisperToGm = (text) => sendChat("Butler", `/w gm ${text}`, null, { noarchive: true });

  // Kept in Roll20's saved state, so the music goes on after the sandbox restarts.
  const nowPlaying = () => (state.BombadilsButler ??= { playlistId: null, trackId: null });

  // The jukebox folder also lists loose tracks, as plain ids.
  const playlists = () =>
    JSON.parse(Campaign().get("jukeboxfolder") || "[]").filter((entry) => typeof entry === "object");

  const isPlaying = (track) => track.get("playing") && !track.get("softstop");

  function stopMusic() {
    findObjs({ type: "jukeboxtrack" })
      .filter((track) => track.get("playing"))
      .forEach((track) => track.set({ playing: false, softstop: false }));
    Object.assign(nowPlaying(), { playlistId: null, trackId: null });
  }

  function pickTrack(playlist, previousId) {
    const tracks = playlist.i.map((id) => getObj("jukeboxtrack", id)).filter(Boolean);
    const others = tracks.filter((track) => track.id !== previousId);
    const choices = others.length ? others : tracks;
    return choices[randomInteger(choices.length) - 1];
  }

  function playTrackFrom(playlist, previousId) {
    const track = pickTrack(playlist, previousId);
    stopMusic();
    track.set({ playing: true, softstop: false });
    Object.assign(nowPlaying(), { playlistId: playlist.id, trackId: track.id });
    log(`Butler: ${playlist.n} plays "${track.get("title")}"`);
  }

  function setMood(mood) {
    if (mood === "stop") {
      stopMusic();
      return;
    }
    const playlist = playlists().find(({ n: name }) => name === mood);
    if (!playlist || !pickTrack(playlist)) {
      whisperToGm(`There is no "${mood}" playlist with music in it.`);
      return;
    }
    const { playlistId, trackId } = nowPlaying();
    const track = getObj("jukeboxtrack", trackId);
    const alreadyOn = playlistId === playlist.id && track && isPlaying(track);
    if (!alreadyOn) playTrackFrom(playlist);
  }

  // Roll20 sets "softstop" when a track reaches its end.
  function onTrackEnd(track) {
    const { playlistId, trackId } = nowPlaying();
    if (track.id !== trackId || !track.get("softstop")) return;
    const playlist = playlists().find(({ id }) => id === playlistId);
    if (playlist && pickTrack(playlist)) playTrackFrom(playlist, trackId);
  }

  // Each command gets the text after its name and decides what to accept.
  // Every command here must also be in bot/commands.json.
  const COMMANDS = new Map([["mood", setMood]]);

  on("ready", () => {
    on("chat:message", ({ type, playerid, content }) => {
      if (type !== "api" || !playerIsGM(playerid)) return;
      const [, name, text] = COMMAND.exec(content.trim()) ?? [];
      COMMANDS.get(name)?.(text);
    });
    on("change:jukeboxtrack:softstop", onTrackEnd);
    log(`Butler: ready for ${[...COMMANDS.keys()].join(", ")}`);
  });
})();
