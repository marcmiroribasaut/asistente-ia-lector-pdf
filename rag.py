import json
import re
import sys
import time
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader
from rank_bm25 import BM25Okapi

load_dotenv()

CARPETA_PDFS = Path(r"C:\projectes personals\pdfsprova")
CARPETA_INDICES = Path("indices")
MODELO_EMB = "gemini-embedding-001"
MODELO_CHAT = "models/gemini-3.6-flash"
LOTE = 50

INSTRUCCIONES = """Eres un asistente que responde preguntas sobre un documento.
Reglas:
- Responde SOLO con la información de los fragmentos que te paso.
- Si los fragmentos no contienen la respuesta, responde exactamente: "No encuentro eso en el documento." No uses conocimiento propio.
- Cita siempre la página entre paréntesis, así: (pág. 5).
- Responde en el idioma de la pregunta y de forma breve."""

_cliente_defecto = None


def obtener_cliente(api_key=None):
    """Cliente con la clave dada, o el de por defecto (GEMINI_API_KEY del entorno)."""
    global _cliente_defecto
    if api_key:
        return genai.Client(api_key=api_key)
    if _cliente_defecto is None:
        _cliente_defecto = genai.Client()
    return _cliente_defecto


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


def extraer_trozos(ruta_pdf, tam=600, solape=120):
    """Divide el PDF en trozos de ~tam caracteres, recordando la página."""
    lector = PdfReader(ruta_pdf)
    trozos = []
    for num, pagina in enumerate(lector.pages, start=1):
        texto = (pagina.extract_text() or "").strip()
        if len(texto) < 80:  # descarta diapositivas casi vacías
            continue
        inicio = 0
        while inicio < len(texto):
            fin = inicio + tam
            trozos.append({"pagina": num, "texto": texto[inicio:fin]})
            if fin >= len(texto):
                break
            inicio += tam - solape
    return trozos


def embed_textos(textos, tipo, cliente=None):
    """Convierte textos en vectores. tipo: RETRIEVAL_DOCUMENT o RETRIEVAL_QUERY."""
    cliente = cliente or obtener_cliente()
    vectores = []
    for i in range(0, len(textos), LOTE):
        lote = textos[i : i + LOTE]
        for intento in range(3):
            try:
                r = cliente.models.embed_content(
                    model=MODELO_EMB,
                    contents=lote,
                    config=types.EmbedContentConfig(task_type=tipo),
                )
                vectores.extend(e.values for e in r.embeddings)
                break
            except Exception as e:
                if intento == 2:
                    raise
                espera = 15 * (intento + 1)
                print(f"  Fallo ({str(e)[:150]}). Reintento en {espera}s...")
                time.sleep(espera)
        if len(textos) > 1:
            print(f"  {min(i + LOTE, len(textos))}/{len(textos)} trozos procesados")
    return vectores


def cargar_o_crear_indice(ruta_pdf, cliente=None):
    """Crea el índice del PDF o lo recupera del disco si ya existe."""
    CARPETA_INDICES.mkdir(exist_ok=True)
    archivo = CARPETA_INDICES / f"{ruta_pdf.stem}.json"
    if archivo.exists():
        print(f"Índice recuperado de {archivo}")
        return json.loads(archivo.read_text(encoding="utf-8"))

    print("Creando índice (solo la primera vez)...")
    trozos = extraer_trozos(ruta_pdf)
    if not trozos:
        return {"trozos": [], "vectores": []}
    vectores = embed_textos(
        [t["texto"] for t in trozos], "RETRIEVAL_DOCUMENT", cliente
    )
    indice = {"trozos": trozos, "vectores": vectores}
    archivo.write_text(json.dumps(indice), encoding="utf-8")
    return indice


def tokenizar(texto):
    return re.findall(r"\w+", texto.lower())


def buscar(pregunta, indice, k=4, cliente=None):
    """Búsqueda híbrida: significado (embeddings) + palabras clave (BM25)."""
    trozos = indice["trozos"]

    # 1) Por significado
    q = np.array(embed_textos([pregunta], "RETRIEVAL_QUERY", cliente)[0])
    m = np.array(indice["vectores"])
    sims = (m @ q) / (np.linalg.norm(m, axis=1) * np.linalg.norm(q))
    orden_semantico = np.argsort(sims)[::-1]

    # 2) Por palabras clave
    bm25 = BM25Okapi([tokenizar(t["texto"]) for t in trozos])
    puntos = bm25.get_scores(tokenizar(pregunta))
    orden_palabras = np.argsort(puntos)[::-1]

    # 3) Fusión de los dos rankings (Reciprocal Rank Fusion)
    fusion = {}
    for orden in (orden_semantico, orden_palabras):
        for posicion, i in enumerate(orden[:30]):
            fusion[int(i)] = fusion.get(int(i), 0) + 1 / (60 + posicion)
    mejores = sorted(fusion, key=fusion.get, reverse=True)[:k]

    return [{**trozos[i], "puntuacion": float(sims[i])} for i in mejores]


def responder(pregunta, indice, k=8, cliente=None):
    """Busca los fragmentos relevantes y pide a la IA que responda citando páginas."""
    cliente = cliente or obtener_cliente()
    fragmentos = buscar(pregunta, indice, k, cliente)
    contexto = "\n\n".join(f"[pág. {f['pagina']}]\n{f['texto']}" for f in fragmentos)
    prompt = f"Fragmentos del documento:\n\n{contexto}\n\nPregunta: {pregunta}"

    for intento in range(3):
        try:
            r = cliente.models.generate_content(
                model=MODELO_CHAT,
                contents=prompt,
                config=types.GenerateContentConfig(system_instruction=INSTRUCCIONES),
            )
            return r.text, fragmentos
        except Exception as e:
            saturado = "503" in str(e) or "UNAVAILABLE" in str(e)
            if intento < 2 and saturado:
                time.sleep(5 * (intento + 1))
                continue
            raise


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
        try:
            respuesta, fragmentos = responder(pregunta, indice)
        except Exception as e:
            print(f"\n[Error: {e}]\n")
            continue
        print(f"\n{respuesta}\n")
        paginas = sorted({f["pagina"] for f in fragmentos})
        print(f"(Páginas consultadas: {', '.join(map(str, paginas))})\n")