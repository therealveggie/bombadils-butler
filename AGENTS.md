# Working on Bombadil's Butler

See `README.md` for what each folder is. Commands are listed once, in `bot/commands.json`; after changing it, run `uv run python -m bot.commands` to rebuild `bot/commands.md`.

## Roll20 Mod script

The script is TypeScript, with a main file and one file per command in `roll20/src/`. Roll20 gets a single bundled JavaScript file. Keep new commands in their own files.

After every change to the script:

1. In `roll20/`, run `uv run npm test`. It builds `dist/butler.js`, checks the types and runs the tests. Run `uv run npm ci` first in a new checkout.
2. On the [Mod Scripts page](https://app.roll20.net/campaigns/scripts/22337124) of the "Bombadil's Butler" game, replace the contents of the `butler.js` script with `dist/butler.js` and save. Never edit the script there directly, and leave the other games alone.
3. Check that the Mod console on that page says `Butler: ready for` followed by the commands, then try the change in the game.

Mute your game tab before any test that can play music, and send `!mood stop` when you're done.

## Python checks

`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy`.
