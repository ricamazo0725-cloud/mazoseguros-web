import { supabaseAdmin, json } from "@/lib/serverAuth";
import { validSignature } from "@/lib/whatsappCore";
import { handleMetaEvent } from "@/lib/metaInbound";
import { sendMessage, metaConfigured } from "@/lib/whatsapp";

// Webhook de la línea de Meta Cloud API.
//   GET  → verificación que hace Meta al guardar la URL (META_WA_VERIFY_TOKEN)
//   POST → mensajes entrantes y estados de entrega, firmados con META_APP_SECRET
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

export async function GET(request) {
  const q = new URL(request.url).searchParams;
  const token = process.env["META_WA_VERIFY_TOKEN"];
  if (!token || q.get("hub.mode") !== "subscribe" || q.get("hub.verify_token") !== token) {
    return json({ error: "forbidden" }, 403);
  }
  return new Response(q.get("hub.challenge") || "", { headers: { "Content-Type": "text/plain" } });
}

export async function POST(request) {
  const raw = await request.text();
  if (!validSignature(raw, request.headers.get("x-hub-signature-256"), process.env["META_APP_SECRET"])) {
    return json({ error: "forbidden" }, 403);
  }
  if (!metaConfigured()) return json({ error: "Faltan las variables META_WA_* en el servidor" }, 500);
  let payload;
  try {
    payload = JSON.parse(raw);
  } catch {
    return json({ error: "JSON inválido" }, 400);
  }
  const sb = supabaseAdmin();
  await handleMetaEvent(payload, {
    sb,
    phoneNumberId: process.env["META_WA_PHONE_NUMBER_ID"],
    send: (to, message, logText) => sendMessage(sb, to, message, logText, "botmazo", "meta"),
  });
  return json({ ok: true });
}
