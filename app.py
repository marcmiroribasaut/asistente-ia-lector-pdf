import hashlib
import io
import os
from pathlib import Path

import streamlit as st
from pypdf import PdfReader

import rag

# En Streamlit Cloud la clave llega por "Secrets"; en local, por el .env
try:
    if "GEMINI_API_KEY" in st.secrets:
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass

CARPETA_SUBIDOS = Path("subidos")
MAX_PAGINAS = 60
LIMITE_PREGUNTAS = 10

st.set_page_config(page_title="Asistente de PDFs", page_icon="📄")
st.title("📄 Asistente de PDFs")
st.caption("Sube un PDF y pregúntale lo que quieras. Responde citando la página.")
st.caption("⚠️ Los textos se envían a la API de Google Gemini: no subas documentos confidenciales.")

st.session_state.setdefault("preguntas", 0)

with st.sidebar:
    st.header("Ajustes")
    clave_usuario = st.text_input(
        "Tu clave de Gemini (opcional)",
        type="password",
        help="Gratis en aistudio.google.com. Con tu clave no hay límite de preguntas por sesión.",
    ).strip()
    contador = st.empty()


def pintar_contador():
    if clave_usuario:
        contador.caption("Usando tu clave: sin límite de sesión.")
    else:
        usadas = st.session_state["preguntas"]
        contador.caption(f"Preguntas de la demo: {usadas}/{LIMITE_PREGUNTAS}")


pintar_contador()
cliente = rag.obtener_cliente(clave_usuario) if clave_usuario else None


def es_cuota(e):
    texto = str(e)
    return "429" in texto or "RESOURCE_EXHAUSTED" in texto


MENSAJE_CUOTA = (
    "Se ha agotado la cuota gratuita de la API (se renueva con el tiempo). "
    "Prueba más tarde o pega tu propia clave de Gemini en el panel lateral."
)


def mostrar_fuentes(fuentes):
    if not fuentes:
        return
    with st.expander("Fragmentos consultados"):
        for f in fuentes:
            st.markdown(f"**Página {f['pagina']}**")
            st.text(f["texto"])


archivo = st.file_uploader("Sube un PDF con texto (no escaneado)", type="pdf")

if archivo is None:
    st.info("Sube un PDF para empezar.")
    st.stop()

contenido = archivo.getvalue()

try:
    n_paginas = len(PdfReader(io.BytesIO(contenido)).pages)
except Exception:
    st.error("No he podido abrir este PDF.")
    st.stop()

if n_paginas > MAX_PAGINAS:
    st.error(f"El PDF tiene {n_paginas} páginas. El máximo en esta demo es {MAX_PAGINAS}.")
    st.stop()

huella = hashlib.sha1(contenido).hexdigest()[:12]

# Indexa solo cuando el PDF cambia
if st.session_state.get("huella") != huella:
    CARPETA_SUBIDOS.mkdir(exist_ok=True)
    ruta = CARPETA_SUBIDOS / f"{huella}.pdf"
    ruta.write_bytes(contenido)
    try:
        with st.spinner("Leyendo e indexando el documento (solo la primera vez)..."):
            st.session_state["indice"] = rag.cargar_o_crear_indice(ruta, cliente)
    except Exception as e:
        st.error(MENSAJE_CUOTA if es_cuota(e) else f"Error al indexar: {e}")
        st.stop()
    st.session_state["huella"] = huella
    st.session_state["mensajes"] = []

indice = st.session_state["indice"]

if not indice["trozos"]:
    st.error("No he podido extraer texto de este PDF. ¿Es un documento escaneado?")
    st.stop()

st.success(f"{archivo.name}: {len(indice['trozos'])} fragmentos indexados.")

# Historial del chat
for m in st.session_state["mensajes"]:
    with st.chat_message(m["role"]):
        st.markdown(m["texto"])
        mostrar_fuentes(m.get("fuentes"))

pregunta = st.chat_input("Escribe tu pregunta sobre el documento")
if pregunta:
    if not clave_usuario and st.session_state["preguntas"] >= LIMITE_PREGUNTAS:
        st.warning(
            f"Has llegado al límite de {LIMITE_PREGUNTAS} preguntas de la demo. "
            "Pega tu propia clave de Gemini en el panel lateral para seguir."
        )
        st.stop()

    st.session_state["mensajes"].append({"role": "user", "texto": pregunta})
    with st.chat_message("user"):
        st.markdown(pregunta)

    with st.chat_message("assistant"):
        with st.spinner("Buscando en el documento..."):
            try:
                respuesta, fragmentos = rag.responder(pregunta, indice, cliente=cliente)
                respuesta = respuesta or "El modelo no ha devuelto respuesta. Prueba otra vez."
            except Exception as e:
                respuesta = MENSAJE_CUOTA if es_cuota(e) else f"Error: {e}"
                fragmentos = []
        st.markdown(respuesta)
        mostrar_fuentes(fragmentos)

    st.session_state["preguntas"] += 1
    pintar_contador()
    st.session_state["mensajes"].append(
        {"role": "assistant", "texto": respuesta, "fuentes": fragmentos}
    )