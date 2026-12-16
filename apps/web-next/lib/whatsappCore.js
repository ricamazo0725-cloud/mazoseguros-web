// Funciones puras para hablar con Meta Cloud API. Los mensajes se siguen armando
// en formato Gupshup (así los devuelven crm_bot_step y crm_advisor_step en
// Supabase) y aquí se traducen al formato de Meta.
import { createHmac, timingSafeEqual } from "node:crypto";

// Límites de Meta (caracteres)
const cut = (s, n) => {
  const chars = Array.from(String(s ?? ""));
  return chars.length > n ? chars.slice(0, n - 1).join("") + "…" : chars.join("");
};

const text = (body) => ({ type: "text", text: { body: cut(body, 4096) } });

// Un mensaje Gupshup → uno o dos mensajes de Meta
export function toMeta(m) {
  if (m.type === "text") return [text(m.text)];
  if (m.type === "image") {
    return [{ type: "image", image: { link: m.originalUrl || m.url, ...(m.caption && { caption: cut(m.caption, 1024) }) } }];
  }
  if (m.type === "audio") return [{ type: "audio", audio: { link: m.url } }];
  if (m.type === "file") return [{ type: "document", document: { link: m.url, ...(m.filename && { filename: m.filename }) } }];
  if (m.type === "quick_reply") {
    return interactive(m.content?.text, 1024, m.content?.header, (body) => ({
      type: "button",
      body,
      action: {
        buttons: (m.options || []).slice(0, 3).map((o) => ({
          type: "reply",
          reply: { id: o.postbackText || o.title, title: cut(o.title, 20) },
        })),
      },
    }));
  }
  if (m.type === "list") {
    return interactive(m.body, 4096, m.title, (body) => ({
      type: "list",
      body,
      action: {
        button: cut(m.globalButtons?.[0]?.title || "Ver opciones", 20),
        sections: (m.items || []).map((s) => ({
          title: cut(s.title, 24),
          rows: (s.options || []).map((o) => ({
            id: o.postbackText || o.title,
            title: cut(o.title, 24),
            ...(o.description && { description: cut(o.description, 72) }),
          })),
        })),
      },
    }));
  }
  throw new Error(`Tipo de mensaje no soportado: ${m.type}`);
}

// Si el texto no cabe en el mensaje con botones, va completo antes
function interactive(bodyText, max, header, build) {
  const long = Array.from(String(bodyText || "")).length > max;
  const node = build({ text: long ? "Elige una opción 👇" : String(bodyText || "Elige una opción 👇") });
  if (header) node.header = { type: "text", text: cut(header, 60) };
  const msg = { type: "interactive", interactive: node };
  return long ? [text(bodyText), msg] : [msg];
}

export function templatePayload(name, lang, params = [], imageUrl = null) {
  const components = [];
  if (imageUrl) components.push({ type: "header", parameters: [{ type: "image", image: { link: imageUrl } }] });
  if (params.length) components.push({ type: "body", parameters: params.map((p) => ({ type: "text", text: String(p) })) });
  return { type: "template", template: { name, language: { code: lang }, components } };
}

// Por qué línea llegó un mensaje guardado (crm_messages.raw)
export function lineOfRaw(raw, metaPhoneId) {
  const id = raw?.entry?.[0]?.changes?.[0]?.value?.metadata?.phone_number_id;
  return metaPhoneId && id === metaPhoneId ? "meta" : "gupshup";
}

export function parseIncoming(m) {
  const reply = m.interactive?.button_reply || m.interactive?.list_reply;
  if (reply) return { type: m.type, body: reply.title, replyId: reply.id };
  if (m.type === "button") return { type: m.type, body: m.button?.text ?? null, replyId: null };
  return { type: m.type, body: m.text?.body ?? m[m.type]?.caption ?? null, replyId: null };
}

// Firma X-Hub-Signature-256 que Meta pone en cada webhook
export function validSignature(rawBody, header, appSecret) {
  if (!appSecret || !header) return false;
  const expected = Buffer.from("sha256=" + createHmac("sha256", appSecret).update(rawBody).digest("hex"));
  const given = Buffer.from(header);
  return given.length === expected.length && timingSafeEqual(given, expected);
}
