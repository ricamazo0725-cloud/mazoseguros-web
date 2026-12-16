import seoConfig from "@/config/seo.json";

export const metadata = {
  title: "Política de privacidad",
  description: "Cómo Mazoseguros trata los datos personales de clientes y visitantes (Ley 1581 de 2012).",
  alternates: { canonical: "/privacidad" },
};

const SECCIONES = [
  {
    titulo: "Quién trata tus datos",
    texto: ["Mazoseguros LTDA, agencia de seguros en Medellín, Colombia, es responsable del tratamiento de los datos personales que recibe por este sitio, por WhatsApp, por correo y en la atención a sus clientes."],
  },
  {
    titulo: "Qué datos recogemos",
    lista: [
      "Identificación y contacto: nombre, documento, celular, correo, ciudad y fecha de nacimiento.",
      "Datos de tus seguros: pólizas, SOAT, revisión técnico-mecánica, placa y datos del vehículo, y fechas de vencimiento.",
      "Lo que nos escribes o envías por WhatsApp o por el formulario: mensajes, audios, fotos y documentos.",
    ],
  },
  {
    titulo: "Para qué los usamos",
    lista: [
      "Atender tus consultas y cotizaciones, y agendar asesorías.",
      "Gestionar tus pólizas y acompañarte en renovaciones, cambios y reclamaciones.",
      "Enviarte recordatorios de vencimiento, felicitaciones y ofertas de nuestros seguros.",
    ],
  },
  {
    titulo: "Con quién se comparten",
    texto: [
      "Con las aseguradoras, cuando es necesario para cotizar, expedir o gestionar tu póliza, y con los proveedores que nos prestan servicios tecnológicos: Meta y Gupshup (WhatsApp), Supabase (base de datos), Hostinger (alojamiento web) y Google (lectura automática de las imágenes de SOAT). Algunos de ellos pueden procesar la información fuera de Colombia.",
      "No vendemos tus datos.",
    ],
  },
  {
    titulo: "Tus derechos",
    texto: ["Según la Ley 1581 de 2012 puedes conocer, actualizar, rectificar y pedir que se supriman tus datos, solicitar prueba de la autorización, revocarla y presentar quejas ante la Superintendencia de Industria y Comercio. Para que dejemos de enviarte mensajes basta con que nos lo pidas."],
  },
  {
    titulo: "Cuánto tiempo los conservamos",
    texto: ["Mientras exista la relación contigo y durante el tiempo que exijan las obligaciones legales y contractuales. Después se eliminan."],
  },
];

export default function PrivacidadPage() {
  const { email, phone } = seoConfig.contact;
  return (
    <div className="max-w-3xl mx-auto px-6 py-20">
      <div className="eyebrow mb-3">Legal</div>
      <h1 className="font-display font-semibold text-4xl sm:text-5xl tracking-tight mb-4">Política de privacidad</h1>
      <p className="text-sm text-muted mb-12">Vigente desde diciembre de 2026.</p>

      <div className="space-y-10 leading-relaxed">
        {SECCIONES.map((s) => (
          <section key={s.titulo}>
            <h2 className="font-display font-semibold text-2xl mb-3">{s.titulo}</h2>
            {s.texto?.map((t) => <p key={t} className="mb-3">{t}</p>)}
            {s.lista && (
              <ul className="list-disc pl-5 space-y-2">
                {s.lista.map((t) => <li key={t}>{t}</li>)}
              </ul>
            )}
          </section>
        ))}
        <section>
          <h2 className="font-display font-semibold text-2xl mb-3">Cómo ejercerlos</h2>
          <p>
            Escríbenos a <a href={`mailto:${email}`} className="underline">{email}</a> o llámanos al{" "}
            <a href={`tel:${phone}`} className="underline">{phone.replace(/^\+57/, "").replace(/(\d{3})(\d{3})(\d{4})/, "$1 $2 $3")}</a>.
            Indica tu nombre, documento y lo que solicitas.
          </p>
        </section>
      </div>
    </div>
  );
}
