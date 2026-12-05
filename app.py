import hashlib
from pathlib import Path

import streamlit as st

from rag import cargar_o_crear_indice, responder

CARPETA_SUBIDOS = Path("subidos")

st.set_page_config(page_title="Asistente de PDFs", page_icon="📄")
st.title("📄 Asistente de PDFs")
st.caption("Sube un PDF y pregúntale lo que quieras. Responde citando la página.")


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
huella = hashlib.sha1(contenido).hexdigest()[:12]

# Indexa solo cuando el PDF cambia
if st.session_state.get("huella") != huella:
    CARPETA_SUBIDOS.mkdir(exist_ok=True)
    ruta = CARPETA_SUBIDOS / f"{huella}.pdf"
    ruta.write_bytes(contenido)
    with st.spinner("Leyendo e indexando el documento (solo la primera vez)..."):
        st.session_state["indice"] = cargar_o_crear_indice(ruta)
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
    st.session_state["mensajes"].append({"role": "user", "texto": pregunta})
    with st.chat_message("user"):
        st.markdown(pregunta)

    with st.chat_message("assistant"):
        with st.spinner("Buscando en el documento..."):
            try:
                respuesta, fragmentos = responder(pregunta, indice)
                respuesta = respuesta or "El modelo no ha devuelto respuesta. Prueba otra vez."
            except Exception as e:
                respuesta, fragmentos = f"Error: {e}", []
        st.markdown(respuesta)
        mostrar_fuentes(fragmentos)

    st.session_state["mensajes"].append(
        {"role": "assistant", "texto": respuesta, "fuentes": fragmentos}
    )