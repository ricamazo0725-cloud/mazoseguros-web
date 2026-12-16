// Solo para rutas de servidor (app/api/*). Envía mensajes de WhatsApp y los
// registra en el historial del CRM. Hay dos líneas mientras dura el cambio:
//  · "gupshup": la línea anterior (variables GUPSHUP_*)
//  · "meta": la línea nueva en Meta Cloud API (variables META_WA_*)
// Las respuestas salen por la línea por la que escribió la persona. Los envíos
// que inicia la agencia salen por Meta solo cuando WHATSAPP_LINEA=meta.
import { toMeta, templatePayload, lineOfRaw } from "./whatsappCore.js";

const GUPSHUP = "https://api.gupshup.io/wa/api/v1";
export const GRAPH = "https://graph.facebook.com/v23.0";
const env = (k) => process.env[k];

export const metaConfigured = () => Boolean(env("META_WA_TOKEN") && env("META_WA_PHONE_NUMBER_ID"));
export const primaryLine = () => (env("WHATSAPP_LINEA") === "meta" && metaConfigured() ? "meta" : "gupshup");

export function lineNumber(line = primaryLine()) {
  return String((line === "meta" ? env("META_WA_NUMBER") : env("GUPSHUP_SOURCE")) || "").replace(/\D/g, "");
}

async function lastInbound(sb, phone) {
  const { data: c } = await sb.from("crm_contacts").select("id").eq("phone", phone).maybeSingle();
  if (!c) return null;
  const { data } = await sb
    .from("crm_messages")
    .select("created_at, raw")
    .eq("contact_id", c.id)
    .eq("direction", "in")
    .order("created_at", { ascending: false })
    .limit(1)
    .maybeSingle();
  return data;
}

export async function lineFor(sb, phone) {
  if (!metaConfigured()) return "gupshup";
  const last = await lastInbound(sb, phone);
  return last ? lineOfRaw(last.raw, env("META_WA_PHONE_NUMBER_ID")) : primaryLine();
}

async function postGupshup(path, fields) {
  const apiKey = env("GUPSHUP_API_KEY");
  const source = env("GUPSHUP_SOURCE");
  const appName = env("GUPSHUP_APP_NAME");
  if (!apiKey || !source || !appName) throw new Error("Faltan las variables GUPSHUP_* en el servidor");
  const res = await fetch(`${GUPSHUP}/${path}`, {
    method: "POST",
    headers: { apikey: apiKey, "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ channel: "whatsapp", source, "src.name": appName, ...fields }),
  });
  const raw = await res.text();
  let gs;
  try {
    gs = JSON.parse(raw);
  } catch {
    gs = { status: "error", raw };
  }
  if (!res.ok || gs.status === "error") {
    throw new Error("Gupshup rechazó el mensaje: " + String(gs.message || raw).slice(0, 200));
  }
  return { messageId: gs.messageId || null, status: gs.status || "submitted", raw: gs };
}

async function postMeta(phone, payload) {
  const res = await fetch(`${GRAPH}/${env("META_WA_PHONE_NUMBER_ID")}/messages`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env("META_WA_TOKEN")}`, "Content-Type": "application/json" },
    body: JSON.stringify({ messaging_product: "whatsapp", to: phone, ...payload }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(`Meta rechazó el mensaje: ${body?.error?.message || res.status}`.slice(0, 250));
  return { messageId: body.messages?.[0]?.id || null, status: "submitted", raw: body };
}

// Envía sin registrar. `message` va en formato Gupshup.
export async function deliver(sb, phone, message, line) {
  if ((line || (await lineFor(sb, phone))) !== "meta") {
    return postGupshup("msg", { destination: phone, message: JSON.stringify(message) });
  }
  let sent;
  for (const payload of toMeta(message)) sent = await postMeta(phone, payload);
  return sent;
}

async function logOutbound(sb, phone, text, sent, sentBy) {
  await sb.rpc("crm_log_outbound", {
    p_phone: phone,
    p_body: text,
    p_wa_message_id: sent.messageId,
    p_sent_by: sentBy,
    p_status: sent.status,
    p_raw: sent.raw,
  });
}

// Cualquier mensaje de sesión ya armado (texto, imagen, botones…). Solo dentro de la ventana de 24 h.
export async function sendMessage(sb, phone, message, logText, sentBy = "botmazo", line) {
  const sent = await deliver(sb, phone, message, line);
  await logOutbound(sb, phone, logText || message.text || message.caption || `[${message.type}]`, sent, sentBy);
  return sent;
}

// Texto libre (solo dentro de la ventana de 24 h desde el último mensaje de esa persona)
export async function sendText(sb, phone, text, sentBy = "botmazo") {
  return sendMessage(sb, phone, { type: "text", text }, text, sentBy);
}

// Plantillas aprobadas (sirven fuera de la ventana de 24 h). `key`: VENCIMIENTO,
// CUMPLEANOS, ASESOR o SOAT. En Gupshup la variable guarda el id de la
// plantilla (GUPSHUP_TPL_<key>_ID) y en Meta su nombre (META_TPL_<key>).
const templateId = (key, line) => env(line === "meta" ? `META_TPL_${key}` : `GUPSHUP_TPL_${key}_ID`);
export const hasTemplate = (key) => Boolean(templateId(key, primaryLine()));

export async function sendTemplate(sb, phone, key, params, logText, sentBy = "botmazo", imageUrl = null) {
  const line = primaryLine();
  const id = templateId(key, line);
  let sent;
  if (line === "meta") {
    sent = await postMeta(phone, templatePayload(id, env("META_TPL_LANG") || "es_CO", params, imageUrl));
  } else {
    const fields = { destination: phone, template: JSON.stringify({ id, params }) };
    if (imageUrl) fields.message = JSON.stringify({ type: "image", image: { link: imageUrl } });
    sent = await postGupshup("template/msg", fields);
  }
  await logOutbound(sb, phone, logText, sent, sentBy);
  return sent;
}

// Último mensaje entrante y horas que le quedan a la ventana de 24 h (0 = cerrada)
export async function windowInfo(sb, phone) {
  const last = await lastInbound(sb, phone);
  if (!last) return { open: false, hoursLeft: 0, lastIn: null };
  const left = 23.5 - (Date.now() - new Date(last.created_at).getTime()) / 3600000;
  return { open: left > 0, hoursLeft: Math.max(0, Math.floor(left * 10) / 10), lastIn: last.created_at };
}

// ¿Esta persona escribió en las últimas 24 h? (WhatsApp solo deja texto libre en esa ventana)
export async function windowOpen(sb, phone) {
  return (await windowInfo(sb, phone)).open;
}
