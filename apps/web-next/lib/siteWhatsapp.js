import seoConfig from "../config/seo.json";

// Número de WhatsApp que muestra la web (solo dígitos, con 57). Con
// NEXT_PUBLIC_WHATSAPP_NUMBER se cambia en todos los botones a la vez y gana
// sobre lo guardado en /admin; se aplica al volver a compilar.
export function siteWhatsapp(fromAdmin) {
  return (process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || fromAdmin || seoConfig.contact.whatsapp).replace(/\D/g, "");
}
