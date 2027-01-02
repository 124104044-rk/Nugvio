import { api } from "@/lib/api";

/**
 * Send a request that adds or changes money, so that it counts once even if it is sent twice.
 *
 * The problem: you tap "Add ₹500", the server saves it, and the connection drops before the answer arrives.
 * The app shows an error, you tap again, and ₹500 is added twice.
 * The fix: every action gets an id, sent as the "Idempotency-Key" header. If we don't know how the first try
 * ended, the next identical try sends the same id, and the server answers "already done" instead of repeating it.
 * As soon as there is a definite answer (saved, or refused) the id is forgotten, so adding the same thing
 * again on purpose works. Server side: "ONE REQUEST, ONE CHANGE" in backend/server.py.
 */
const KEEP_MS = 10 * 60 * 1000;
const open = new Map(); // what is being done -> { key, at, sending }

const newKey = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`);

export function postOnce(url, body = {}) {
  const what = `${url} ${JSON.stringify(body)}`;
  let item = open.get(what);
  if (item?.sending) return item.sending; // a double tap: wait for the same answer
  if (!item || Date.now() - item.at > KEEP_MS) item = { key: newKey(), at: Date.now() };
  open.set(what, item);
  item.sending = api.post(url, body, { headers: { "Idempotency-Key": item.key } }).then(
    (res) => { open.delete(what); return res; },
    (error) => {
      const status = error?.response?.status;
      if (status && status < 500) open.delete(what); // refused: nothing was saved
      else item.sending = null;                      // unknown: the next try must use the same id
      throw error;
    },
  );
  return item.sending;
}
