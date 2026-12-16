import { supabaseAdmin, json } from "@/lib/serverAuth";
import { validSignature } from "@/lib/whatsappCore";
import { handleMetaEvent } from "@/lib/metaInbound";
import { sendMessage, metaConfigured, GRAPH } from "@/lib/whatsapp";

// Webhook de la línea de Meta Cloud API.
//   GET  → verificación que hace Meta al guardar la URL (META_WA_VERIFY_TOKEN)
//   POST → mensajes entrantes y estados de entrega, firmados con META_APP_SECRET
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

// Último aviso que llegó desde que arrancó el servidor (para el diagnóstico)
let ultimo = null;
const anotar = (resultado, detalle = {}) => (ultimo = { cuando: new Date().toISOString(), resultado, ...detalle });

// Qué le falta a la línea. No devuelve ninguna clave: solo si existen y si sirven.
async function diagnostico() {
  const env = process.env;
  const falta = ["META_WA_TOKEN", "META_WA_PHONE_NUMBER_ID", "META_APP_SECRET", "SUPABASE_SERVICE_ROLE_KEY"].filter((k) => !env[k]);
  let meta = "sin probar";
  if (metaConfigured()) {
    meta = await fetch(`${GRAPH}/${env["META_WA_PHONE_NUMBER_ID"]}?fields=display_phone_number`, {
      headers: { Authorization: `Bearer ${env["META_WA_TOKEN"]}` },
    })
      .then((r) => r.json())
      .then((b) => (b.display_phone_number ? `bien: ${b.display_phone_number}` : `error: ${b.error?.message}`))
      .catch((e) => `error: ${e.message}`);
  }
  return { faltan: falta, identificadorDelNumero: env["META_WA_PHONE_NUMBER_ID"] || null, token: meta, ultimoAviso: ultimo || "no ha llegado ninguno" };
}

export async function GET(request) {
  const q = new URL(request.url).searchParams;
  const token = process.env["META_WA_VERIFY_TOKEN"];
  if (token && q.get("diagnostico") === token) return json(await diagnostico());
  if (!token || q.get("hub.mode") !== "subscribe" || q.get("hub.verify_token") !== token) {
    return json({ error: "forbidden" }, 403);
  }
  return new Response(q.get("hub.challenge") || "", { headers: { "Content-Type": "text/plain" } });
}

export async function POST(request) {
  const raw = await request.text();
  if (!validSignature(raw, request.headers.get("x-hub-signature-256"), process.env["META_APP_SECRET"])) {
    anotar("rechazado: la firma no coincide, revisa META_APP_SECRET");
    console.warn("WhatsApp: firma del webhook inválida");
    return json({ error: "forbidden" }, 403);
  }
  if (!metaConfigured()) anotar("faltan las variables META_WA_*");
  if (!metaConfigured()) return json({ error: "Faltan las variables META_WA_* en el servidor" }, 500);
  let payload;
  try {
    payload = JSON.parse(raw);
  } catch {
    return json({ error: "JSON inválido" }, 400);
  }
  anotar("procesando");
  const sb = supabaseAdmin();
  const resumen = await handleMetaEvent(payload, {
    sb,
    phoneNumberId: process.env["META_WA_PHONE_NUMBER_ID"],
    send: (to, message, logText) => sendMessage(sb, to, message, logText, "botmazo", "meta"),
  });
  anotar("procesado", resumen);
  return json({ ok: true });
}
