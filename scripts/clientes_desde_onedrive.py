"""Arma el CSV de clientes a partir de las carpetas de OneDrive (Documentos/A-CLIENTES).

Cada carpeta es un cliente con el formato "NOMBRE (ASESOR)". El CSV resultante se
sube en /admin → CRM → Importar clientes (usa crm_import_contacts en modo 'import',
que empareja por documento, teléfono y carpeta, así que se puede subir varias veces).

Uso:
  python scripts/clientes_desde_onedrive.py "C:/Users/.../OneDrive/Documentos/A-CLIENTES"

Salida (scripts/salida/, fuera de git porque trae datos de clientes):
  clientes-onedrive.csv          → para importar
  clientes-onedrive-revisar.csv  → carpetas omitidas o con algo raro para revisar a mano
"""
import csv
import re
import sys
import unicodedata
from pathlib import Path

# Ruta que se guarda en crm_contacts.onedrive_folder (igual que en plantilla-polizas.csv)
ONEDRIVE_PREFIX = "Documentos/A-CLIENTES"
CANCELADAS = "Z-CANCELADAS"
# Carpetas que no son clientes
OMITIR = {"AA-ARCHIVOS"}

# Etiqueta normalizada → asesor. Corrige errores de digitación de las carpetas.
ASESORES = {
    "DANIEL": "Daniel", "DANEL": "Daniel", "DAANIEL": "Daniel", "DANIEL MAZO": "Daniel",
    "DIXON": "Dixon",
    "LINA": "Lina",
    "OFICINA": "Oficina", "OFIS": "Oficina", "0FIS": "Oficina", "OFINA": "Oficina",
    "JAVIER PINEDA": "Javier Pineda",
    "RICARDO": "Ricardo",
    "BLANCA MIRIAM": "Blanca Miriam", "BLANCAMIRIAM": "Blanca Miriam", "BLANCA MRIAM": "Blanca Miriam",
    "BLANCA MIRIM": "Blanca Miriam", "PREFERENCIALBLANCA MIRIAM": "Blanca Miriam",
    "JORGE BUSTAMANTE": "Jorge Bustamante", "JRGE BUSTAMANTE": "Jorge Bustamante",
    "JORGE VALENCIA": "Jorge Valencia",
    "YENNY ARRIETA": "Yenny Arrieta", "YENNY": "Yenny Arrieta", "JENY ARRIETA": "Yenny Arrieta",
    "ALEIDA": "Aleida", "ALEDA": "Aleida",
    "ADALBERTO": "Adalberto",
    "KATHERINE": "Katherine", "KATERIN": "Katherine", "KATE": "Katherine",
    "LORENZO": "Lorenzo",
    "AMPARO MAZO": "Amparo Mazo",
    "ALEJANDRO BARRERA": "Alejandro Barrera",
}


def norm(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn" or c == "\u0303")  # conserva la Ñ
    s = unicodedata.normalize("NFC", s).upper().replace("/", " ")
    return re.sub(r"\s+", " ", s).strip()


def separar(nombre_carpeta):
    """'GUSTAVO FERNANDEZ (OFINA) (PENDIENTE)' → ('GUSTAVO FERNANDEZ', ['OFINA', 'PENDIENTE']).
    Tolera el ')' faltante y '8' por '('."""
    s = re.sub(r"\s8([A-Za-z])", r" (\1", nombre_carpeta)  # "LOPERA 8OFICINA)"
    nombre, _, resto = s.partition("(")
    etiquetas = [t.strip() for t in re.findall(r"([^()]+)", resto) if t.strip()] if resto else []
    return nombre.strip(), etiquetas


def asesor_de(etiqueta):
    """Devuelve (asesor, nota). Si la etiqueta no es solo un asesor, queda como nota."""
    t = norm(etiqueta)
    if not t:
        return "", ""
    if t in ASESORES:
        return ASESORES[t], ""
    if t.startswith("NO "):  # "NO PONER RICARDO", "NO INGRESAR"
        return "", etiqueta
    # "EVENTOS OFICINA SANDRA", "esposa sara OFIS": asesor reconocible dentro de la etiqueta
    for alias in sorted(ASESORES, key=len, reverse=True):
        if re.search(rf"(^|\s){re.escape(alias)}($|\s)", t):
            return ASESORES[alias], etiqueta
    return "", etiqueta


def clientes(raiz):
    filas, revisar, vistos = [], [], {}
    carpetas = [(d, False) for d in sorted(raiz.iterdir()) if d.is_dir()]
    canceladas = raiz / CANCELADAS
    if canceladas.is_dir():
        carpetas = [(d, False) for d, _ in carpetas if d.name != CANCELADAS]
        carpetas += [(d, True) for d in sorted(canceladas.iterdir()) if d.is_dir()]

    for d, cancelada in carpetas:
        rel = d.relative_to(raiz).as_posix()
        if norm(d.name) in OMITIR:
            revisar.append((rel, "omitida: no es un cliente"))
            continue
        if re.fullmatch(r"[A-Z](-[A-Z])+", d.name):  # "A-B-C-D-E": carpeta de agrupación
            n = sum(1 for _ in d.iterdir())
            revisar.append((rel, f"omitida: carpeta de agrupación ({n} elementos)"))
            continue

        nombre, etiquetas = separar(d.name)
        if any("NO INGRESAR" in norm(t) for t in etiquetas):
            revisar.append((rel, "omitida: la carpeta dice NO INGRESAR"))
            continue
        asesor, notas = "", []
        for t in etiquetas:
            a, nota = asesor_de(t)
            asesor = asesor or a
            if nota:
                notas.append(f"Etiqueta de la carpeta: {nota}")
        if notas:
            revisar.append((rel, f"etiqueta sin asesor claro: {' / '.join(etiquetas)} → asesor '{asesor or '(ninguno)'}'"))
        estado = "perdido" if cancelada or any("CANCELAD" in norm(t) for t in etiquetas) else "cliente"
        if cancelada:
            notas.append("Carpeta en Z-CANCELADAS")
        if not any(d.iterdir()):
            revisar.append((rel, "carpeta vacía (se importa igual)"))

        clave = norm(nombre)
        if clave in vistos:
            revisar.append((rel, f"mismo nombre que '{vistos[clave]}': se importan como clientes distintos"))
        vistos.setdefault(clave, rel)

        filas.append({
            "nombre": nombre,
            "asesor": asesor,
            "estado": estado,
            "notas": " · ".join(notas),
            "carpeta_cliente": f"{ONEDRIVE_PREFIX}/{rel}",
        })

    sueltos = [f.name for f in raiz.iterdir() if f.is_file()]
    for f in sorted(sueltos):
        revisar.append((f, "archivo suelto en A-CLIENTES (no es carpeta de cliente)"))
    return filas, revisar


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows no es UTF-8 por defecto
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    raiz = Path(sys.argv[1])
    if not raiz.is_dir():
        sys.exit(f"No existe la carpeta: {raiz}")
    filas, revisar = clientes(raiz)

    salida = Path(__file__).parent / "salida"
    salida.mkdir(exist_ok=True)
    # utf-8-sig + ';' para que Excel en Windows lo abra bien; el importador detecta el separador
    with open(salida / "clientes-onedrive.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), delimiter=";")
        w.writeheader()
        w.writerows(filas)
    with open(salida / "clientes-onedrive-revisar.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["carpeta", "motivo"])
        w.writerows(revisar)

    por_asesor = {}
    for r in filas:
        por_asesor[r["asesor"] or "(sin asesor)"] = por_asesor.get(r["asesor"] or "(sin asesor)", 0) + 1
    print(f"{len(filas)} clientes · {sum(r['estado'] == 'perdido' for r in filas)} cancelados · {len(revisar)} para revisar")
    for a, n in sorted(por_asesor.items(), key=lambda x: -x[1]):
        print(f"  {n:4}  {a}")
    print(f"→ {salida / 'clientes-onedrive.csv'}")


if __name__ == "__main__":
    main()
