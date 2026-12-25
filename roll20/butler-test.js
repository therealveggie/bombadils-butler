// Test Mod script: whispers to the GM when a "!mood <name>" command arrives.

on("chat:message", (msg) => {
  if (msg.type !== "api" || !playerIsGM(msg.playerid)) return;
  const match = /^!mood ([a-z][a-z0-9-]{0,30})$/.exec(msg.content.trim());
  if (!match) return;
  log(`Butler: got mood ${match[1]}`);
  sendChat("Butler", `/w gm Got the command: mood ${match[1]}`, null, { noarchive: true });
});

on("ready", () => log("Butler: test script ready"));
