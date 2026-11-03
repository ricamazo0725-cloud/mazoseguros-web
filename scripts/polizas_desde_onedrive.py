"""Lee los PDF de pólizas de las carpetas de clientes (Documentos/A-CLIENTES) y arma el JSON para importar.

Reconoce los formatos de carátula más comunes (SURA autos, SURA salud, Solidaria, SBS, Equidad) con
pdftotext, sin enviar nada a internet. Descarta cotizaciones, cartas, recibos, etc. Por cada póliza
(aseguradora + número) se queda con la vigencia más reciente; los datos del tomador (cédula, celular,
correo) completan al cliente si el nombre coincide con el de la carpeta.

Uso:
  python -I scripts/polizas_desde_onedrive.py "C:/.../A-CLIENTES"                 → todos los clientes
  python -I scripts/polizas_desde_onedrive.py "C:/.../A-CLIENTES" "ABUNDIO" "LINA"  → solo carpetas que contengan esos textos

Salida (scripts/salida/):
  polizas-onedrive.json          → /admin → Importar clientes (empareja al cliente por su carpeta)
  polizas-onedrive-revisar.csv   → PDF que parecen pólizas pero no se pudieron leer, con contraseña, dudas
Requiere pdftotext (viene con Git para Windows).
"""
import csv
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from clientes_desde_onedrive import ONEDRIVE_PREFIX, clientes, norm  # noqa: E402

PDFTOTEXT = shutil.which("pdftotext") or "C:/Program Files/Git/mingw64/bin/pdftotext.exe"
HOY = date.today()

# Nombres de archivo que nunca son pólizas (ahorra leer miles de PDF)
NO_POLIZA = re.compile(
    r"coti|cotiza|carta|sarlaf|pagare|recibo|factura|\bfact\b|cuenta de cobro|cobro|acuerdo|objeci|matricula|runt|cedula|camara|\brut\b|certificac|"
    r"clausulado|brochure|anexo no|formulario|comprobante|pago|autorizaci|historia|remisi|carne|tarjeta|"
    r"compraventa|inspecci|declaraci|paz y salvo|ficha|contrato|correo|instructivo|politicas|slip|propuesta|"
    r"firma|^rsx\d|^cp_|reclamaci|aviso|acta|informe|convenio",
    re.I,
)
# Escaneados o con contraseña solo se reportan si el nombre sugiere una póliza
SUGIERE_POLIZA = re.compile(r"p[oó]li[zs]?a|renova|car[aá]tula|soat|endoso|cancela|certificado|vida|salud|\d{8,}", re.I)
MESES = {"ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SEP": 9,
         "OCT": 10, "NOV": 11, "DIC": 12, "ENERO": 1, "FEBRERO": 2, "MARZO": 3, "ABRIL": 4, "MAYO": 5,
         "JUNIO": 6, "JULIO": 7, "AGOSTO": 8, "SEPTIEMBRE": 9, "OCTUBRE": 10, "NOVIEMBRE": 11, "DICIEMBRE": 12}
PLACA = re.compile(r"\b([A-Z]{3}\d{3}|[A-Z]{3}\d{2}[A-Z])\b")


def texto(pdf):
    """Primeras 3 páginas en layout. Devuelve (texto, error)."""
    try:
        r = subprocess.run([PDFTOTEXT, "-enc", "UTF-8", "-l", "3", "-layout", str(pdf), "-"],
                           capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "", "tardó demasiado en leerse"
    err = r.stderr.decode("utf-8", "replace")
    if "Incorrect password" in err:
        return "", "PDF con contraseña"
    t = r.stdout.decode("utf-8", "replace")
    t = "\n".join(re.sub(r"\s{3,}", "  ", l).strip() for l in t.splitlines() if l.strip())
    if len(t) < 80:
        return t, "PDF escaneado (sin texto)"
    return t, ""


def iso(d, m, y):
    try:
        y = int(y)
        y += 2000 if y < 100 else 0
        return date(y, int(m), int(d)).isoformat()
    except ValueError:
        return ""


def dinero(s):
    d = re.sub(r"[^\d]", "", s.split(",00")[0] if re.search(r",00$", s) else s)
    return str(int(d)) if d else ""


def despues(t, etiqueta, patron, lineas=2):
    """Busca `patron` en la misma línea de `etiqueta` o en las siguientes."""
    ls = t.splitlines()
    for i, l in enumerate(ls):
        e = re.search(etiqueta, l, re.I)
        if e:
            for x in [l[e.end():]] + ls[i + 1:i + 1 + lineas]:
                m = re.search(patron, x, re.I)
                if m:
                    return m
    return None


def placa_en(t):
    """Placa en las líneas que siguen al encabezado 'Placa'."""
    ls = t.splitlines()
    for i, l in enumerate(ls):
        if l.startswith("Placa"):
            for x in ls[i:i + 5]:
                m = PLACA.search(x.replace("Placa", ""))
                if m:
                    return m.group(1)
    return ""


# ───────────── Formatos ─────────────
def sura_autos(t):
    if "Suramericana" not in t or not re.search(r"VIGENCIA (DE TU|DEL) SEGURO", t):
        return None
    if re.search(r"documento es la cotizaci|Fecha de cotizaci|presente cotizaci", t, re.I):
        return {"descartar": "cotización"}
    m = re.search(r"(\d{2})-([A-Z]{3})\.?-(\d{4})\s+(\d{2})-([A-Z]{3})\.?-(\d{4})", t)
    if not m:
        return None
    num = re.search(r"\b(9000\d{8})\b", t)
    plan = re.search(r"Plan ([A-Za-zÁÉÍÓÚáéíóúñÑ ]+?)(?:\s{2}| y contiene|$)", t, re.M)
    prima = despues(t, "Valor total con IVA", r"\$\s?([\d.,]+)")
    placa = placa_en(t)
    veh = re.search(r"\b(?:19|20)\d{2}\s+([A-Z][A-Z ]+ - [^\[]+)", t)
    p = plan.group(1).strip() if plan else ""
    return {
        "aseguradora": "Sura", "numero_poliza": num.group(1) if num else "",
        "ramo": "autos", "producto": p,
        "bien_asegurado": " ".join(x for x in [placa, veh.group(1).strip() if veh else ""] if x),
        "placa": placa,
        "inicio_vigencia": iso(m[1], MESES[m[2]], m[3]), "fin_vigencia": iso(m[4], MESES[m[5]], m[6]),
        "prima": dinero(prima.group(1)) if prima else "",
        "renovacion": "Renovación" in t[:300],
        **tomador_sura(t),
    }


def tomador_sura(t):
    out = {}
    # La cédula es el número bajo el encabezado "Cédula" del tomador (no el teléfono)
    i = t.find("TOMADOR")
    m = despues(t[i:], r"C[ée]dula|NIT", r"^\s*(\d{6,10})\b", 2) if i >= 0 else None
    if m:
        out["doc"] = m.group(1)
    n = re.search(r"TOMADOR.*\n(?:.*\n){0,4}?([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ .]{8,})(?:\s{2}|$)", t, re.M)
    if n and not re.search(r"NOMBRE|CORREO|DIRECCI|TEL", n.group(1)):
        out["tomador"] = n.group(1).strip()
    tel = re.search(r"Número de contacto.*\n.*?\b\d{6,10}\s+(3\d{9})\b", t)
    if tel:
        out["tel"] = tel.group(1)
    em = re.search(r"\b([\w.+-]+@[\w-]+\.[\w.]+)\b", t)
    if em and "sura" not in em.group(1).lower():
        out["email"] = em.group(1).lower()
    return out


def sura_salud(t):
    if "vida suramericana" not in t.lower() or "Vigencia del seguro" not in t:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})\s+(\d{4})-(\d{2})-(\d{2})(?:.*\$([\d.]+))?", t)
    if not m:
        return None
    num = re.search(r"\b(0900\d{8})\b", t)
    plan = re.search(r"PLAN (SALUD [A-ZÁÉÍÓÚ ]+|[A-ZÁÉÍÓÚ ]*VIDA[A-ZÁÉÍÓÚ ]*)", t)
    tom = re.search(r"Tomador\s+Tipo y número.*\n(.+?)\s{2}[A-Z]{1,3}\s?(\d{6,10})", t)
    ramo = "vida" if plan and "VIDA" in plan.group(1) else "salud"
    return {
        "aseguradora": "Sura", "numero_poliza": num.group(1) if num else "", "ramo": ramo,
        "producto": plan.group(1).title().strip() if plan else "",
        "inicio_vigencia": f"{m[1]}-{m[2]}-{m[3]}", "fin_vigencia": f"{m[4]}-{m[5]}-{m[6]}",
        "prima": dinero(m[7]) if m[7] else "",
        **({"tomador": tom.group(1).strip(), "doc": tom.group(2)} if tom else {}),
    }


def solidaria(t):
    if "solidaria" not in t.lower():
        return None
    m = re.search(r"VIGENCIA DE LA P[ÓO]LIZA: Inicia D[ií]a (\d+) Mes (\d+) A[ñn]o (\d{4}).*?termina D[ií]a (\d+) Mes (\d+) A[ñn]o (\d{4})", t)
    if not m:
        return None
    num = re.search(r"P[óo]liza (?:Individual|Matriz)?:?\s*(\d{6,})", t)
    mov = re.search(r"Tipo de Movimiento:\s*([A-ZÁÉÍÓÚ ]+?)(?:\s{2}|P[ÓO]|$)", t)
    placa = re.search(r"PLACA:\s*([A-Z0-9]{5,6})", t)
    prima = re.search(r"PRIMA TOTAL A PAGAR:.*\n.*\$[ *(]*([\d,.-]+)\)?\s*$", t, re.M)
    tom = re.search(r"TOMADOR\s+NOMBRE:\s*(.+?)\s{2}.*?No\.\s*([\d.]+)", t)
    movimiento = mov.group(1).strip() if mov else ""
    return {
        "aseguradora": "Solidaria", "numero_poliza": num.group(1) if num else "",
        "ramo": "autos" if placa else ramo_por_texto(t), "producto": "",
        "bien_asegurado": placa.group(1) if placa else "", "placa": placa.group(1) if placa else "",
        "inicio_vigencia": iso(m[1], m[2], m[3]), "fin_vigencia": iso(m[4], m[5], m[6]),
        "prima": "" if "-" in (prima.group(1) if prima else "") else dinero(prima.group(1)) if prima else "",
        "cancelada": bool(re.search(r"REVOCA|CANCELA", movimiento)),
        # Una revocación o modificación es un anexo: no reemplaza los datos de la carátula
        "anexo": bool(movimiento) and not re.search(r"EXPEDICI|RENOVACI", movimiento), "movimiento": movimiento,
        **({"tomador": tom.group(1).strip(), "doc": re.sub(r"\D", "", tom.group(2))} if tom else {}),
    }


def sbs(t):
    if "SBS SEGUROS" not in t.upper():
        return None
    m = re.search(r"Vigencia:\s*(\d{2})/(\d{2})/(\d{4})\s*-\s*(\d{2})/(\d{2})/(\d{4})", t)
    if not m:
        return None
    num = re.search(r"POLIZA No\..*\n\s*(\d{5,})", t)
    total = re.search(r"\(3900\)0*(\d+)", t)
    mov = re.search(r"POLIZA No\.\s+ANEXO No\s+(.+?)\s{2}SUCURSAL", t)
    movimiento = mov.group(1).strip() if mov else ""
    return {
        # El ramo sale de la carpeta (HOTEL, INCENDIO…): el comprobante de SBS no lo dice
        "aseguradora": "SBS", "numero_poliza": num.group(1) if num else "", "ramo": "otro", "producto": "",
        "inicio_vigencia": iso(m[1], m[2], m[3]), "fin_vigencia": iso(m[4], m[5], m[6]),
        # Las modificaciones (anexos) cobran solo la diferencia: la prima se toma de la póliza nueva o renovación
        "prima": total.group(1) if total and re.search(r"NUEVA|RENOVACION", movimiento) else "",
        "anexo": not re.search(r"NUEVA|RENOVACION", movimiento), "movimiento": movimiento,
        "cancelada": bool(re.search(r"CANCELA|REVOCA", movimiento)),
    }


def equidad(t):
    if "equidad" not in t.lower():
        return None
    m = re.search(r"Desde:\s*(\d{2})/(\d{2})/(\d{4}).*?Hasta:\s*(\d{2})/(\d{2})/(\d{4})", t)
    if not m:
        return None
    num = re.search(r"N[ºo°]\.? de (?:certificado|p[óo]liza)\s+([A-Z0-9-]+)", t, re.I)
    placa = re.search(r"Placa:\s*([A-Z0-9]{5,6})", t)
    prima = despues(t, "TOTAL A PAGAR", r"\$\s?([\d.]+)\s*$")
    return {
        "aseguradora": "Equidad", "numero_poliza": num.group(1) if num else "",
        "ramo": "autos" if placa else ramo_por_texto(t), "producto": "",
        "bien_asegurado": placa.group(1) if placa else "", "placa": placa.group(1) if placa else "",
        "inicio_vigencia": iso(m[1], m[2], m[3]), "fin_vigencia": iso(m[4], m[5], m[6]),
        "prima": dinero(prima.group(1)) if prima else "",
    }


def colmena(t):
    if "Colmena" not in t or "POLIZA MATRIZ" not in t:
        return None
    matriz = re.search(r"VIDA GRUPO\s+(\d+)", t)
    cert = re.search(r"No\. Certificado:\s*(\d+)", t)
    ini = re.search(r"Inicio de vigencia de este certificado a partir de:\s*(\d{2})/(\d{2})/(\d{4})", t)
    aseg = re.search(r"\n([A-Z][a-záéíóúñ]+(?: [A-Z][a-záéíóúñ]+)*)\s{2}([A-Z][a-záéíóúñ]+(?: [A-Z][a-záéíóúñ]+)*)\s{2}\d{2}/\d{2}/\d{4}", t)
    valor = re.search(r"Basico De Vida\s+Amparo Basico\s+([\d,]+)", t)
    if not (matriz and ini):
        return None
    return {
        "aseguradora": "Colmena", "numero_poliza": f"{matriz.group(1)}-{cert.group(1)}" if cert else matriz.group(1),
        "ramo": "vida", "producto": "Vida grupo",
        "bien_asegurado": " ".join(x for x in [f"{aseg.group(1)} {aseg.group(2)}" if aseg else "",
                                                f"(valor asegurado ${valor.group(1).replace(',', '.')})" if valor else ""] if x),
        "inicio_vigencia": iso(ini[1], ini[2], ini[3]), "fin_vigencia": "", "prima": "",
        "nota": "Renovación automática, sin fecha de fin",
    }


def estado(t):
    if "SEGUROS DEL ESTADO" not in t.upper() and "CARÁTULA PÓLIZA DE SEGURO" not in t:
        return None
    # Fila de la tabla: expedición (d m a) · desde (d m a hora) · hasta (d m a hora) · días
    m = re.search(r"\b\d{1,2}\s+\d{1,2}\s+20\d{2}\s+(\d{1,2})\s+(\d{1,2})\s+(20\d{2})\s+[\d:]+\s+(\d{1,2})\s+(\d{1,2})\s+(20\d{2})", t)
    if not m:
        return None
    num = despues(t, r"POLIZA No\.", r"\b(\d{6,})\s*$", 2)
    clase = re.search(r"^([A-ZÁÉÍÓÚ ]{6,}?)\s+\d+\s+DIA\s+MES", t, re.M)
    tom = re.search(r"TOMADOR:\s*(.+?)\s{2}(?:CC|CE|NIT|C\.C\.)\s+(\d{6,10})", t)
    tel = re.search(r"TELEFONO\s+(3\d{9})\b", t)
    placa = re.search(r"Placas?:\s*([A-Z]{3}\d{2}[0-9A-Z])", t)
    prima = despues(t, r"TOTAL A PAGAR", r"\$\s?([\d.,]+)\s*$", 1)
    movimiento = clase.group(1).strip() if clase else ""
    return {
        "aseguradora": "Estado", "numero_poliza": num.group(1) if num else "",
        "ramo": "autos" if placa else "otro", "producto": (re.search(r"PRODUCTO:\s*(.+?)(?:\s{2}|$)", t, re.M) or [None, ""])[1],
        "bien_asegurado": placa.group(1) if placa else "", "placa": placa.group(1) if placa else "",
        "inicio_vigencia": iso(m[1], m[2], m[3]), "fin_vigencia": iso(m[4], m[5], m[6]),
        "prima": dinero(prima.group(1)) if prima else "",
        "cancelada": bool(re.search(r"CANCELA|REVOCA", movimiento)),
        "anexo": bool(movimiento) and not re.search(r"EMISION|RENOVACI", movimiento), "movimiento": movimiento,
        **({"tomador": tom.group(1).strip(), "doc": tom.group(2)} if tom else {}),
        **({"tel": tel.group(1)} if tel else {}),
    }


FORMATOS = [sura_autos, sura_salud, solidaria, sbs, equidad, colmena, estado]

# ───────────── Lector genérico (HDI, Estado, Mundial, Previsora…): las filas quedan para verificar ─────────────
ASEGURADORAS = [
    ("HDI", r"\bHDI\b|Liberty Seguros"), ("Estado", r"SEGUROS DEL ESTADO"), ("Mundial", r"MUNDIAL DE SEGUROS"),
    ("Previsora", r"PREVISORA"), ("Solidaria", r"SOLIDARIA"), ("Sura", r"SURAMERICANA"), ("SBS", r"SBS SEGUROS"),
    ("Equidad", r"EQUIDAD SEGUROS|LA EQUIDAD"), ("Bolívar", r"SEGUROS BOL[IÍ]VAR"), ("Qualitas", r"QU[AÁ]LITAS"),
    ("Allianz", r"ALLIANZ"), ("AXA Colpatria", r"AXA COLPATRIA"), ("Mapfre", r"MAPFRE"), ("Colmena", r"COLMENA"),
    ("Positiva", r"POSITIVA COMPA"), ("Zurich", r"ZURICH"), ("Chubb", r"CHUBB"), ("Confianza", r"SEGUROS CONFIANZA"),
    ("Berkley", r"BERKLEY"), ("Cardif", r"CARDIF"),
]
FECHAS = [  # (regex, función que devuelve (d, m, y))
    (r"\b(20\d{2})-([A-Z]{3})-(\d{2})\b", lambda g: (g[2], MESES.get(g[1], 0), g[0])),             # 2026-MAR-17
    (r"\b(\d{1,2})[-/ ]([A-Z]{3})\.?[-/ ](20\d{2})\b", lambda g: (g[0], MESES.get(g[1], 0), g[2])),  # 17-MAR.-2026
    (r"\b(20\d{2})[-/](\d{2})[-/](\d{2})\b", lambda g: (g[2], g[1], g[0])),                         # 2026-03-17
    (r"\b(\d{1,2})[-/](\d{1,2})[-/](20\d{2})\b", lambda g: (g[0], g[1], g[2])),                     # 17/03/2026
    (r"D\s*(\d{1,2})\s*/\s*M\s*(\d{1,2})\s*/\s*A\s*(20\d{2})", lambda g: g),                          # D 12 / M 04 / A2025
    (r"D[ií]a\s+(\d{1,2})\s+Mes\s+(\d{1,2})\s+A[ñn]o\s+(20\d{2})", lambda g: g),                      # Día 10 Mes 07 Año 2026
    (r"\b(\d{1,2}) de ([a-zA-Z]+) de (20\d{2})\b", lambda g: (g[0], MESES.get(g[1].upper(), 0), g[2])),  # 14 de marzo de 2026
    (r"\b(\d{2})\s+(\d{2})\s+(20\d{2})\b", lambda g: g),                                              # 17 03 2026 (columnas)
]


def fechas_en(t):
    out = []
    for rx, f in FECHAS:
        for m in re.finditer(rx, t, re.I):
            d, mo, y = f(m.groups())
            s = iso(d, mo, y) if mo else ""
            if s:
                out.append((m.start(), s))
    return [s for _, s in sorted(out)]


def vigencia(t):
    """El par (inicio, fin) de un año que más se repite; si no hay, el par más cercano a 'vigencia'."""
    fs = fechas_en(t)
    anuales, otros = {}, {}
    for i, a in enumerate(fs):
        for b in fs[i + 1:i + 5]:
            dias = (date.fromisoformat(b) - date.fromisoformat(a)).days
            if 360 <= dias <= 370:
                anuales[(a, b)] = anuales.get((a, b), 0) + 1
            elif 28 <= dias <= 1830:
                otros[(a, b)] = otros.get((a, b), 0) + 1
    pares = anuales or otros
    if not pares:
        return None
    return max(pares, key=lambda k: (pares[k], k[1]))


def numero_generico(t, pdf):
    plano = re.sub(r"[\s-]", "", t)
    # Solidaria: 515-83-994000000601-3 → 994000000601
    m = re.search(r"\b(9940\d{8})\b", pdf.stem) or re.search(r"\b(9940\d{8})\b", t)
    if m:
        return m.group(1)
    # Del nombre del archivo, si también está en el texto (sin fechas ni años)
    for c in sorted(re.findall(r"\d[\d-]{4,}\d", pdf.stem), key=len, reverse=True):
        if re.fullmatch(r"\d{1,2}-\d{1,2}-\d{2,4}|20\d{2}(-?20\d{2})?", c):
            continue
        if c.replace("-", "") in plano:
            return c
    m = re.search(r"P[óo]liza\s*(?:No\.?|N[úuº°]m(?:ero)?\.?|#)\s*:?\s*([A-Z]{0,3}\d[\d-]{4,})", t, re.I)
    return m.group(1).strip("-") if m else ""


def generico(t, pdf):
    if not parece_poliza(t) or re.search(r"cotizaci[óo]n|propuesta|slip", t[:800], re.I):
        return None
    cuentas = [(len(re.findall(rx, t, re.I)), nombre) for nombre, rx in ASEGURADORAS]
    n, aseg = max(cuentas)
    v = vigencia(t)
    if not n or not v:
        return None
    num = numero_generico(t, pdf)
    placa = re.search(r"PLACA\s*:?\s*([A-Z]{3}\s?\d{2}[0-9A-Z])\b", t, re.I) or PLACA.search(norm(pdf.parent.name))
    prima = despues(t, r"TOTAL A PAGAR", r"\$\s?\**\s?([\d][\d.,]{4,})\s*$", 2)
    cabeza = t[:1500]
    prima = prima if prima and int(dinero(prima.group(1)) or 0) <= 60_000_000 else None  # más es el valor asegurado
    return {
        # El ramo sale primero de la carpeta (AUTOS, SALUD…); el texto solo si la carpeta no dice nada
        "aseguradora": aseg, "numero_poliza": num, "ramo": "otro", "ramo_texto": ramo_por_texto(cabeza), "producto": "",
        "bien_asegurado": placa.group(1).replace(" ", "") if placa else "", "placa": placa.group(1).replace(" ", "") if placa else "",
        "inicio_vigencia": v[0], "fin_vigencia": v[1], "prima": dinero(prima.group(1)) if prima else "",
        "cancelada": bool(re.search(r"CANCELACI[ÓO]N|REVOCACI[ÓO]N", cabeza)),
        "anexo": bool(re.search(r"CANCELACI[ÓO]N|REVOCACI[ÓO]N|MODIFICACI[ÓO]N|ANEXO DE|ENDOSO", cabeza)),
        "nota": "Leída con el lector genérico: verificar",
    }


def ramo_por_texto(s):
    s = norm(s)
    for pat, ramo in [(r"SOAT", "soat"), (r"\bAUTOS?\b|AUTOMOVIL|VEHICUL|\bMOTOS?\b|\bPLACA\b", "autos"), (r"SALUD", "salud"),
                      (r"VIDA|EXEQUI", "vida"), (r"CUMPLIMIENTO|CAUCION|CAUSION", "cumplimiento"),
                      (r"RESPONSABILIDAD CIVIL|\bRC\b", "responsabilidad civil"),
                      (r"HOGAR|INCENDIO|PYME|HOTEL|EMPRESA|TODO RIESGO DA", "propiedades"), (r"OBRA|CONSTRUC", "obras civiles")]:
        if re.search(pat, s):
            return ramo
    return "otro"


def parece_poliza(t):
    return bool(re.search(r"p[óo]liza", t, re.I) and re.search(r"vigencia|desde", t, re.I)
                and not re.search(r"cotizaci[óo]n", t[:600], re.I))


def mismo_nombre(a, b):
    ta, tb = set(norm(a).split()), set(norm(b).split())
    return len(ta & tb) >= 2


# ───────────── Proceso por cliente ─────────────
def leer_pdf(pdf):
    t, err = texto(pdf)
    if err:
        return pdf, None, err
    for f in FORMATOS:
        r = f(t)
        if r:
            return pdf, r, ""
    r = generico(t, pdf)
    if r:
        if re.search(r"cancela|revoca", pdf.stem, re.I):  # "CANCELACION.pdf": no reemplaza la carátula
            r.update(cancelada=True, anexo=True)
        return pdf, r, ""
    return pdf, None, "parece póliza pero el formato no se reconoce" if parece_poliza(t) else "no es póliza"


def procesar(raiz, cliente, pdfs_leidos):
    carpeta = raiz / cliente["carpeta_cliente"][len(ONEDRIVE_PREFIX) + 1:]
    filas, revisar, datos = {}, [], {}
    for pdf, r, err in pdfs_leidos:
        rel = pdf.relative_to(raiz).as_posix()
        if err:
            if err != "no es póliza" and (not err.startswith("PDF") or SUGIERE_POLIZA.search(pdf.stem)):
                revisar.append((cliente["nombre"], rel, err))
            continue
        if "descartar" in r:
            continue
        ruta_norm = norm(pdf.relative_to(carpeta).parent.as_posix())
        cancelada = r.pop("cancelada", False) or bool(re.search(r"CANCELAD|VENDID|NO SE TOMA|NO LA TOM", ruta_norm))
        notas = []
        if re.search(r"CANCELAD|VENDID|NO SE TOMA|NO LA TOM", ruta_norm):
            notas.append(f"Carpeta: {pdf.relative_to(carpeta).parent.as_posix()}")
        if r.get("movimiento") and not r.get("anexo"):
            notas.append(r["movimiento"].capitalize())
        if r.pop("renovacion", False):
            notas.append("Renovación")
            if cancelada:
                revisar.append((cliente["nombre"], rel, "la carpeta dice cancelada pero el PDF es una renovación"))
        if r.get("nota"):
            notas.append(r["nota"])
        if r["ramo"] == "otro":
            r["ramo"] = ramo_por_texto(ruta_norm)
        if r["ramo"] == "otro" and r.get("placa"):
            r["ramo"] = "autos"
        if r["ramo"] == "otro":
            r["ramo"] = r.get("ramo_texto", "otro")
        # Datos del tomador solo si es el mismo cliente de la carpeta
        if r.get("tomador") and mismo_nombre(r["tomador"], cliente["nombre"]) or (not r.get("tomador") and r.get("doc") and r["aseguradora"] == "Sura"):
            for k in ("doc", "tel", "email"):
                if r.get(k) and not datos.get(k) and len(set(r[k])) > 2:  # descarta 1111111, 0000000…
                    datos[k] = r[k]
        elif r.get("tomador"):
            notas.append(f"Tomador: {r['tomador']}")
        # Sin número, la misma póliza de varios años se reconoce por la placa o por la carpeta del ramo
        clave = (r["aseguradora"], r["numero_poliza"] or r.get("placa") or f"{r['ramo']}:{pdf.relative_to(carpeta).parts[0]}")
        fila = {
            "aseguradora": r["aseguradora"], "numero_poliza": r["numero_poliza"], "ramo": r["ramo"],
            "producto": r.get("producto", ""), "bien_asegurado": r.get("bien_asegurado", ""),
            "inicio_vigencia": r["inicio_vigencia"], "fin_vigencia": r["fin_vigencia"], "prima": r["prima"],
            "estado": "cancelada" if cancelada
                      else "vencida" if r["fin_vigencia"] and r["fin_vigencia"] < HOY.isoformat() else "vigente",
            "ruta_archivo": f"{ONEDRIVE_PREFIX}/{rel}", "notas": " · ".join(notas),
            "_anexo": r.get("anexo", False),
        }
        if not r["numero_poliza"]:
            revisar.append((cliente["nombre"], rel, "póliza leída sin número"))
        prev = filas.get(clave)
        if prev is None:
            filas[clave] = fila
            continue
        # Misma póliza: gana la vigencia más reciente; un anexo no reemplaza los datos de la carátula
        if fila["_anexo"] and not prev["_anexo"]:
            if fila["estado"] == "cancelada" and fila["fin_vigencia"] >= prev["fin_vigencia"]:
                prev["estado"] = "cancelada"
                prev["notas"] = " · ".join(x for x in [prev["notas"], fila["notas"]] if x)
            continue
        if (fila["fin_vigencia"], fila["inicio_vigencia"]) > (prev["fin_vigencia"], prev["inicio_vigencia"]) or prev["_anexo"]:
            if prev["estado"] == "cancelada" and prev["fin_vigencia"] == fila["fin_vigencia"]:
                fila["estado"] = "cancelada"
            fila["prima"] = fila["prima"] or prev["prima"]
            filas[clave] = fila
        elif fila["estado"] == "cancelada" and fila["fin_vigencia"] == prev["fin_vigencia"]:
            prev["estado"] = "cancelada"

    out = []
    for f in filas.values():
        f.pop("_anexo")
        row = {"carpeta_cliente": cliente["carpeta_cliente"], "nombre": cliente["nombre"]}
        if datos.get("doc"):
            row.update(tipo_documento="NIT" if len(datos["doc"]) in (9,) and datos["doc"].startswith(("8", "9")) else "CC",
                       documento=datos["doc"])
        if datos.get("tel"):
            row["telefono"] = datos["tel"]
        if datos.get("email"):
            row["email"] = datos["email"]
        row.update(f)
        if not cliente.get("asesor") is None and cliente.get("asesor"):
            row["asesor"] = cliente["asesor"]
        out.append({k: v for k, v in row.items() if v not in ("", None)})
    return out, revisar


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    raiz = Path(sys.argv[1])
    filtros = [norm(f) for f in sys.argv[2:]]
    lista, _ = clientes(raiz)
    if filtros:
        lista = [c for c in lista if any(f in norm(c["carpeta_cliente"]) for f in filtros)]

    trabajos = []
    for c in lista:
        carpeta = raiz / c["carpeta_cliente"][len(ONEDRIVE_PREFIX) + 1:]
        pdfs = [p for p in carpeta.rglob("*") if p.suffix.lower() == ".pdf" and not NO_POLIZA.search(p.stem)]
        trabajos.append((c, pdfs))
    total = sum(len(p) for _, p in trabajos)
    print(f"{len(lista)} clientes · {total} PDF por leer")

    todas, revisar, hechos = [], [], 0
    with ThreadPoolExecutor(8) as ex:
        for c, pdfs in trabajos:
            leidos = list(ex.map(leer_pdf, pdfs))
            hechos += len(pdfs)
            filas, rev = procesar(raiz, c, leidos)
            todas += filas
            revisar += rev
            if filtros or hechos % 200 < len(pdfs):
                print(f"  {hechos}/{total}  {c['nombre']}: {len(filas)} pólizas")

    salida = Path(__file__).parent / "salida"
    salida.mkdir(exist_ok=True)
    # Las leídas con un formato conocido se importan tal cual; las del lector genérico van a un CSV para revisar
    # en Excel (mismas columnas, se importa por la misma pantalla cuando estén corregidas)
    confiables = [r for r in todas if "lector genérico" not in r.get("notas", "")]
    verificar = [r for r in todas if "lector genérico" in r.get("notas", "")]
    (salida / "polizas-onedrive.json").write_text(json.dumps(confiables, ensure_ascii=False, indent=2), encoding="utf-8")
    columnas = list(dict.fromkeys(k for r in verificar for k in r))
    with open(salida / "polizas-onedrive-verificar.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columnas, delimiter=";")
        w.writeheader()
        w.writerows(verificar)
    print(f"{len(confiables)} confiables → polizas-onedrive.json · {len(verificar)} por verificar → polizas-onedrive-verificar.csv")
    with open(salida / "polizas-onedrive-revisar.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["cliente", "archivo", "motivo"])
        w.writerows(revisar)
    vig = [r for r in todas if r["estado"] == "vigente" and r.get("fin_vigencia", "9999") >= HOY.isoformat()]
    print(f"{len(todas)} pólizas · {len(vig)} vigentes · {len({r['carpeta_cliente'] for r in todas})} clientes con pólizas · {len(revisar)} para revisar")
    print(f"→ {salida / 'polizas-onedrive.json'}")


if __name__ == "__main__":
    main()
