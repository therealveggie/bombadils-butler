// Runs in the Roll20 game tab. Listens to the Butler on this PC, puts "!" in front
// of each command it gets and sends it in chat. It has no command list of its own.
// Tells the Butler when the turn order is opened or closed, which turn-order.js notes.

const GAME = "Bombadil's Butler";
const EVENTS_URL = "http://localhost:8765/events";
const TURN_ORDER_URL = "http://localhost:8765/turn-order";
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

function reportTurnOrder() {
  const turnOrder = document.documentElement.dataset.butlerTurnOrder;
  if (!turnOrder) return; // The game is still loading.
  fetch(TURN_ORDER_URL, { method: "POST", body: turnOrder }).then(
    ({ ok }) => log(ok ? "Reported turn order:" : "Turn order not accepted:", turnOrder),
    () => log("Can't report the turn order:", turnOrder),
  );
}

function watchTurnOrder() {
  new MutationObserver(reportTurnOrder).observe(document.documentElement, {
    attributeFilter: ["data-butler-turn-order"],
  });
}

function listen() {
  const events = new EventSource(EVENTS_URL);
  events.onopen = () => {
    log("Connected to", EVENTS_URL);
    reportTurnOrder(); // The Butler may have just started.
  };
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
    watchTurnOrder();
  } else {
    log("Not the Butler's game, doing nothing:", document.title);
  }
}

start();
