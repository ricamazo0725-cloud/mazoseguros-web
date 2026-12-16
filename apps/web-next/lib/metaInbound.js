// Lo que antes hacía n8n con los webhooks de Gupshup, ahora para la línea de Meta:
// guardar el mensaje, pedirle la respuesta al bot (Supabase) y enviarla.
import { parseIncoming } from "./whatsappCore.js";

const MEDIA = ["image", "document", "audio", "video", "sticker"];
const IGNORED = ["reaction", "system", "unsupported"];

async function rpc(sb, name, args) {
  const { data, error } = await sb.rpc(name, args);
  if (error) throw new Error(`${name}: ${error.message}`);
  return data;
}

// Devuelve un resumen de lo que pasó, para el diagnóstico del webhook
export async function handleMetaEvent(payload, { sb, phoneNumberId, send }) {
  const resumen = { mensajes: 0, estados: 0, otroNumero: null, errores: [] };
  for (const entry of payload?.entry || []) {
    for (const { value } of entry.changes || []) {
      // La misma app puede recibir eventos de otros números: solo atendemos el nuestro
      if (value?.metadata?.phone_number_id !== phoneNumberId) {
        resumen.otroNumero = value?.metadata?.phone_number_id ?? "sin identificador";
        console.warn("WhatsApp: evento de otro número", resumen.otroNumero);
        continue;
      }
      for (const s of value.statuses || []) {
        resumen.estados++;
        await rpc(sb, "crm_update_status", { p_wa_message_id: s.id, p_status: s.status });
      }
      for (const m of value.messages || []) {
        resumen.mensajes++;
        try {
          await handleMessage(m, value, { sb, send });
        } catch (e) {
          console.error("WhatsApp entrante:", m.id, e.message);
          resumen.errores.push(e.message.slice(0, 200));
        }
      }
    }
  }
  return resumen;
}

async function handleMessage(m, value, { sb, send }) {
  if (IGNORED.includes(m.type)) return;
  // Meta reintenta el webhook: no responder dos veces
  const { data: seen } = await sb.from("crm_messages").select("id").eq("wa_message_id", m.id).maybeSingle();
  if (seen) return;

  const name = value.contacts?.find((c) => c.wa_id === m.from)?.profile?.name || null;
  const { type, body, replyId } = parseIncoming(m);
  await rpc(sb, "crm_log_inbound", {
    p_phone: m.from,
    p_wa_name: name,
    p_body: body,
    p_type: type,
    p_wa_message_id: m.id,
    p_raw: { entry: [{ changes: [{ value: { metadata: value.metadata, messages: [m] } }] }] },
  });

  // Los archivos de un asesor son SOAT: los procesa /api/crm/media/ingest
  if (MEDIA.includes(type) && (await rpc(sb, "crm_is_advisor", { p_phone: m.from }))) return;

  const step = await rpc(sb, "crm_bot_step", { p_phone: m.from, p_name: name, p_text: body, p_reply_id: replyId });
  for (const out of step?.messages || []) await send(m.from, out.message, out.text);
}
