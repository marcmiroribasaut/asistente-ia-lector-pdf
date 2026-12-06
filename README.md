# Asistente de PDFs (RAG)

Asistente basado en IA en Python que responde preguntas sobre un PDF citando la página de donde sale cada dato.

ABIERTO Y DISPONIBLE PARA TODO EL MUNDO:
🔗 **Demo online:** https://asistente-ia-5r7doyof8gt3at7qqh8yvz.streamlit.app/

<img width="1272" height="502" alt="Captura de pantalla 2026-12-05 173432" src="https://github.com/user-attachments/assets/45078dd3-2789-4e29-9554-de0a898ad61c" />

## Cómo funciona
1. Extrae el texto del PDF y lo divide en trozos, guardando la página de cada uno.
2. Calcula embeddings de cada trozo (Gemini) y los guarda en un índice local.
3. Para cada pregunta combina búsqueda semántica y búsqueda por palabras clave (BM25) y fusiona los resultados.
4. Pasa los mejores fragmentos al modelo, que responde solo con esa información y cita la página.
5. Si el documento no contiene la respuesta, lo dice en vez de inventar.

## Instalación
1. `python -m venv .venv` y activarlo
2. `pip install -r requirements.txt`
3. Crear `.env` con `GEMINI_API_KEY=tu_clave`
4. `python rag.py nombre_del_pdf`

## Limitaciones conocidas / Aspectos a mejorar en el futuro
- Solo lee texto. Las tablas o gráficos que sean imágenes no se extraen.
- La búsqueda por palabras clave no reduce las palabras a su raíz.
- Probado con documentos de hasta ~10 páginas.
- Depende de una cuota gratuita, no es ilimitado.

## Tecnologías
Python, Google Gemini API, pypdf, NumPy, rank-bm25

## Evaluación

Probado con un manual de 9 páginas y 16 preguntas escritas a mano (12 con respuesta
en el documento, 3 sin ella y 1 sobre una tabla en imagen). Script: `eval.py`.

| Métrica | Resultado |
|---|---|
| Respuestas correctas | 11/12 |
| Página citada correcta | 12/12 |
| Página correcta entre los fragmentos recuperados | 12/12 |
| Preguntas sin respuesta en el documento rechazadas | 3/3 |

Es una evaluación informal: un solo documento, preguntas escritas por mí, una sola
ejecución y comprobación por palabras clave. Sirve para detectar fallos, no como
medida general de precisión.

**Fallos conocidos**
- En preguntas que piden una lista de requisitos, a veces la respuesta omite parte
  (por ejemplo, no mencionó la carta que debe llevar el transportista).
- No lee tablas ni gráficos que estén como imagen.
