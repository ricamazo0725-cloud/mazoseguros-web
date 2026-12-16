import test from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { toMeta, lineOfRaw, templatePayload, parseIncoming, validSignature } from "../lib/whatsappCore.js";
import { handleMetaEvent } from "../lib/metaInbound.js";

test("texto e imagen de Gupshup pasan al formato de Meta", () => {
  assert.deepEqual(toMeta({ type: "text", text: "hola" }), [{ type: "text", text: { body: "hola" } }]);
  assert.deepEqual(toMeta({ type: "image", originalUrl: "https://x/a.jpg", caption: "c" }), [
    { type: "image", image: { link: "https://x/a.jpg", caption: "c" } },
  ]);
  assert.deepEqual(toMeta({ type: "audio", url: "https://x/a.ogg" }), [{ type: "audio", audio: { link: "https://x/a.ogg" } }]);
});

test("botones: conservan el id de cada opción", () => {
  const [m] = toMeta({
    type: "quick_reply",
    content: { type: "text", header: "Seguro", text: "¿Seguimos?" },
    options: [{ title: "📅 Agendar asesoría", postbackText: "m_agendar" }],
  });
  assert.equal(m.interactive.type, "button");
  assert.equal(m.interactive.action.buttons[0].reply.id, "m_agendar");
  assert.ok(m.interactive.action.buttons[0].reply.title.length <= 20);
});

test("botones con texto largo: primero el texto completo, luego los botones", () => {
  const out = toMeta({ type: "quick_reply", content: { text: "a".repeat(1500) }, options: [{ title: "Ver menú", postbackText: "menu" }] });
  assert.equal(out.length, 2);
  assert.equal(out[0].text.body.length, 1500);
  assert.ok(out[1].interactive.body.text.length <= 1024);
});

test("lista: secciones, filas e ids", () => {
  const [m] = toMeta({
    type: "list", title: "Mazoseguros", body: "Elige", globalButtons: [{ title: "Ver opciones" }],
    items: [{ title: "Seguros", options: [{ title: "🚗 Autos", description: "d", postbackText: "s_auto" }] }],
  });
  assert.equal(m.interactive.action.button, "Ver opciones");
  assert.deepEqual(m.interactive.action.sections[0].rows[0], { id: "s_auto", title: "🚗 Autos", description: "d" });
});

test("plantilla con imagen y parámetros", () => {
  const t = templatePayload("vencimiento", "es_CO", ["Ana", "SOAT"], "https://x/a.jpg").template;
  assert.equal(t.name, "vencimiento");
  assert.equal(t.language.code, "es_CO");
  assert.equal(t.components[0].type, "header");
  assert.deepEqual(t.components[1].parameters.map((p) => p.text), ["Ana", "SOAT"]);
});

test("cada conversación sale por la línea por la que llegó", () => {
  const raw = { entry: [{ changes: [{ value: { metadata: { phone_number_id: "111" } } }] }] };
  assert.equal(lineOfRaw(raw, "111"), "meta");
  assert.equal(lineOfRaw(raw, "222"), "gupshup");
  assert.equal(lineOfRaw(null, "111"), "gupshup");
});

test("respuestas entrantes", () => {
  assert.deepEqual(parseIncoming({ type: "interactive", interactive: { list_reply: { id: "s_auto", title: "Autos" } } }),
    { type: "interactive", body: "Autos", replyId: "s_auto" });
  assert.deepEqual(parseIncoming({ type: "button", button: { text: "Ver recordatorios" } }),
    { type: "button", body: "Ver recordatorios", replyId: null });
  assert.equal(parseIncoming({ type: "image", image: { caption: "soat" } }).body, "soat");
});

test("firma del webhook", () => {
  const sig = "sha256=" + createHmac("sha256", "s").update("{}").digest("hex");
  assert.equal(validSignature("{}", sig, "s"), true);
  assert.equal(validSignature("{ }", sig, "s"), false);
  assert.equal(validSignature("{}", sig, ""), false);
});

function fakeSb({ seen = false, advisor = false, botMessages = [] } = {}) {
  const calls = [];
  const chain = { select: () => chain, eq: () => chain, maybeSingle: async () => ({ data: seen ? { id: 1 } : null }) };
  return {
    calls,
    from: () => chain,
    rpc: async (name, args) => {
      calls.push([name, args]);
      if (name === "crm_bot_step") return { data: { messages: botMessages } };
      if (name === "crm_is_advisor") return { data: advisor };
      return { data: null };
    },
  };
}
const event = (value) => ({ entry: [{ changes: [{ value: { metadata: { phone_number_id: "111" }, ...value } }] }] });
const msg = { id: "wamid.1", from: "573000000000", type: "text", text: { body: "hola" } };
const run = async (sb, payload) => {
  const sent = [];
  await handleMetaEvent(payload, { sb, phoneNumberId: "111", send: async (to, m, log) => sent.push([to, m, log]) });
  return sent;
};

test("mensaje nuevo: se guarda, responde el bot", async () => {
  const sb = fakeSb({ botMessages: [{ message: { type: "text", text: "menú" }, text: "menú" }] });
  const sent = await run(sb, event({ contacts: [{ wa_id: msg.from, profile: { name: "Ana" } }], messages: [msg] }));
  assert.deepEqual(sb.calls.map((c) => c[0]), ["crm_log_inbound", "crm_bot_step"]);
  assert.equal(sb.calls[0][1].p_wa_name, "Ana");
  assert.equal(lineOfRaw(sb.calls[0][1].p_raw, "111"), "meta");
  assert.deepEqual(sent, [[msg.from, { type: "text", text: "menú" }, "menú"]]);
});

test("reintento de Meta: no se procesa dos veces", async () => {
  const sb = fakeSb({ seen: true });
  assert.deepEqual(await run(sb, event({ messages: [msg] })), []);
  assert.deepEqual(sb.calls, []);
});

test("foto de un asesor: solo se guarda (la lee el lector de SOAT)", async () => {
  const sb = fakeSb({ advisor: true });
  await run(sb, event({ messages: [{ id: "w2", from: msg.from, type: "image", image: { id: "m1" } }] }));
  assert.deepEqual(sb.calls.map((c) => c[0]), ["crm_log_inbound", "crm_is_advisor"]);
});

test("estados de entrega y eventos de otra línea", async () => {
  const sb = fakeSb();
  await run(sb, event({ statuses: [{ id: "wamid.1", status: "delivered" }] }));
  await run(sb, { entry: [{ changes: [{ value: { metadata: { phone_number_id: "999" }, messages: [msg] } }] }] });
  assert.deepEqual(sb.calls, [["crm_update_status", { p_wa_message_id: "wamid.1", p_status: "delivered" }]]);
});
