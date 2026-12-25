// Runs in the Roll20 game tab. Listens to the Butler on this PC, puts "!" in front
// of each command it gets and sends it in chat. It has no command list of its own.

const GAME = "Bombadil's Butler";
const EVENTS_URL = "http://localhost:8765/events";
const ONE_SHORT_LINE = /^[^\p{C}\p{Zl}\p{Zp}]{1,200}$/u;
const RETRY_MS = 5000;

const log = (...args) => console.info("[Butler]", ...args);

function findChat() {
  const chat = document.getElementById("textchat-input");
  const box = chat?.querySelector("textarea");
  const button = chat?.querySelector("button");
  return box && button ? { box, button } : null;
}

// This all happens in one go, so a key press can't land halfway through.
function sendToChat(text) {
  const chat = findChat();
  if (!chat) {
    log("Chat box not found, command not sent:", text);
    return;
  }
  const { box, button } = chat;
  const { value: draft, selectionStart, selectionEnd, scrollTop } = box;
  const focused = document.activeElement;

  let accepted = false;
  try {
    box.value = text;
    button.click();
    accepted = box.value === "";
  } finally {
    box.value = draft;
    box.setSelectionRange(selectionStart, selectionEnd);
    box.scrollTop = scrollTop;
    if (focused && document.activeElement !== focused) focused.focus();
  }
  log(accepted ? "Sent:" : "Roll20 may not have accepted:", text);
}

function listen() {
  const events = new EventSource(EVENTS_URL);
  events.onopen = () => log("Connected to", EVENTS_URL);
  events.onmessage = ({ data }) => {
    if (ONE_SHORT_LINE.test(data)) sendToChat(`!${data}`);
    else log("Ignored:", data);
  };
  events.onerror = () => {
    // The browser retries dropped connections itself, but gives up on refused ones.
    if (events.readyState === EventSource.CLOSED) {
      log("Can't connect. Is the server running, and is local access allowed?");
      setTimeout(listen, RETRY_MS);
    }
  };
}

// The game takes a while to load, and other Roll20 games must be left alone.
function start() {
  if (!findChat()) {
    setTimeout(start, 1000);
  } else if (document.title.replace("’", "'").startsWith(GAME)) {
    listen();
  } else {
    log("Not the Butler's game, doing nothing:", document.title);
  }
}

start();
