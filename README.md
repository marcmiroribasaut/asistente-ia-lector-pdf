# Asistente de PDFs (RAG)

Asistente en Python que responde preguntas sobre un PDF citando la página de donde sale cada dato.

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

## Limitaciones conocidas
- Solo lee texto. Las tablas o gráficos que sean imágenes no se extraen.
- La búsqueda por palabras clave no reduce las palabras a su raíz.
- Probado con documentos de hasta ~10 páginas.

## Tecnologías
Python, Google Gemini API, pypdf, NumPy, rank-bm25