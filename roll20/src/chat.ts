/** Whispers to the GM, without keeping it in the chat archive. */
export function whisperToGm(text: string): void {
  sendChat("Butler", `/w gm ${text}`, null, { noarchive: true });
}
