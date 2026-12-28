# extension

A small Chrome extension that runs in the Roll20 game tab. It listens to the bot on this PC (`bot/roll20/bridge.py`), puts `!` in front of each command it gets, and sends it in the game chat. It has no command list of its own.

It also tells the bot two things about the game, each time it connects and whenever they change: whether the turn order is open (`bot/roll20/turn_order.py`), and the names of the maps that aren't archived, as a JSON list sent to `/maps`. `roll20-page.js` runs inside the Roll20 page to see them, and `content.js` passes them on.

It only runs on Roll20's game page, asks for no extension permissions, and sends nothing to or from games not called "Bombadil's Butler". Text you are typing in the chat box is put back after each command.

## Try it

1. In Chrome, open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and pick a Windows copy of this folder.
2. On the game's **Mod (API) Scripts** page, add a new script called `butler.js`, paste in the bundle that [`roll20`](../roll20/README.md) builds and save.
3. In Ubuntu, in the repo root, run `uv run python -m bot`.
4. Open the game. When Chrome asks whether Roll20 may access this device, choose **Allow**.
5. In another Ubuntu terminal, run `curl -d "mood combat" localhost:8765/send`.

The music switches to the "combat" playlist. After changing the extension, reload it on `chrome://extensions` and reload the game tab.

If `curl` says no Roll20 tab is connected, look for `[Butler]` lines in the game tab's console.
