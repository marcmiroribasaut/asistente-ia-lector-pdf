import json
import sys
import time
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader

load_dotenv()
client = genai.Client()

CARPETA_PDFS = Path(r"C:\projectes personals\pdfsprova")
CARPETA_INDICES = Path("indices")
MODELO_EMB = "gemini-embedding-001"
LOTE = 50


def resolver_ruta(nombre):
    """Acepta 'pdf10', 'pdf10.pdf' o una ruta completa."""
    ruta = Path(nombre)
    if not ruta.is_absolute():
        ruta = CARPETA_PDFS / nombre
    if not ruta.exists():
        con_extension = Path(str(ruta) + ".pdf")
        if con_extension.exists():
            ruta = con_extension
    if not ruta.is_file():
        raise FileNotFoundError(f"No encuentro el PDF: {ruta}")
    return ruta


def extraer_trozos(ruta_pdf, tam=800, solape=100):
    """Divide el PDF en trozos de ~tam caracteres, recordando la página."""
    lector = PdfReader(ruta_pdf)
    trozos = []
    for num, pagina in enumerate(lector.pages, start=1):
        texto = (pagina.extract_text() or "").strip()
        if not texto:
            continue
        inicio = 0
        while inicio < len(texto):
            fin = inicio + tam
            trozos.append({"pagina": num, "texto": texto[inicio:fin]})
            if fin >= len(texto):
                break
            inicio += tam - solape
    return trozos


def embed_textos(textos, tipo):
    """Convierte textos en vectores. tipo: RETRIEVAL_DOCUMENT o RETRIEVAL_QUERY."""
    vectores = []
    for i in range(0, len(textos), LOTE):
        lote = textos[i : i + LOTE]
        for intento in range(5):
            try:
                r = client.models.embed_content(
                    model=MODELO_EMB,
                    contents=lote,
                    config=types.EmbedContentConfig(task_type=tipo),
                )
                vectores.extend(e.values for e in r.embeddings)
                break
            except Exception as e:
                espera = 15 * (intento + 1)
                print(f"  Fallo ({str(e)[:150]}). Reintento en {espera}s...")
                time.sleep(espera)
        else:
            raise RuntimeError("No se pudieron calcular los embeddings tras 5 intentos.")
        print(f"  {min(i + LOTE, len(textos))}/{len(textos)} trozos procesados")
    return vectores


def cargar_o_crear_indice(ruta_pdf):
    """Crea el índice del PDF o lo recupera del disco si ya existe."""
    CARPETA_INDICES.mkdir(exist_ok=True)
    archivo = CARPETA_INDICES / f"{ruta_pdf.stem}.json"
    if archivo.exists():
        print(f"Índice recuperado de {archivo}")
        return json.loads(archivo.read_text(encoding="utf-8"))

    print("Creando índice (solo la primera vez)...")
    trozos = extraer_trozos(ruta_pdf)
    vectores = embed_textos([t["texto"] for t in trozos], "RETRIEVAL_DOCUMENT")
    indice = {"trozos": trozos, "vectores": vectores}
    archivo.write_text(json.dumps(indice), encoding="utf-8")
    return indice


def buscar(pregunta, indice, k=4):
    """Devuelve los k trozos más parecidos a la pregunta."""
    q = np.array(embed_textos([pregunta], "RETRIEVAL_QUERY")[0])
    m = np.array(indice["vectores"])
    sims = (m @ q) / (np.linalg.norm(m, axis=1) * np.linalg.norm(q))
    mejores = np.argsort(sims)[::-1][:k]
    return [{**indice["trozos"][i], "puntuacion": float(sims[i])} for i in mejores]


if __name__ == "__main__":
    nombre = sys.argv[1] if len(sys.argv) > 1 else "pdf10"
    ruta = resolver_ruta(nombre)
    print(f"Archivo: {ruta}")
    indice = cargar_o_crear_indice(ruta)
    print(f"{len(indice['trozos'])} trozos indexados.\n")

    while True:
        pregunta = input("Pregunta (vacío para salir): ").strip()
        if not pregunta:
            break
        print()
        for r in buscar(pregunta, indice):
            vista = r["texto"][:200].replace("\n", " ")
            print(f"[pág. {r['pagina']} | similitud {r['puntuacion']:.2f}] {vista}...")
        print()