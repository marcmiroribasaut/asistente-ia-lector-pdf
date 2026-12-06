import re
import time
import sys


import rag

PDF = "manual_devol"
PAUSA = 12  # segundos entre preguntas; súbelo si sigue saltando la cuota

CASOS = [
    {"p": "¿Cuántos días naturales tiene el proveedor para presentar por escrito una reclamación de improcedencia?", "todas": ["10"], "pagina": 4},
    {"p": "¿Cuántos días hay para recoger la mercancía de líneas generales en sucursales foráneas?", "todas": ["32"], "pagina": 4},
    {"p": "¿Cuántos días hay para recoger la mercancía de líneas generales en sucursales locales?", "todas": ["22"], "pagina": 4},
    {"p": "¿Qué ocurre con los productos perecederos que no se recogen a tiempo?", "alguna": ["desech"], "pagina": 4},
    {"p": "¿Qué costes asume el proveedor si no recoge la mercancía antes del vencimiento?", "todas": ["flete", "almacenamiento"], "pagina": [7, 8]},    {"p": "¿Cuánto cuesta el almacenamiento?", "todas": ["10%"], "pagina": 8},
    {"p": "¿Qué día y a qué hora se presentan las aclaraciones?", "todas": ["miércoles", "9:00"], "pagina": 9},
    {"p": "¿Cuántos días naturales tiene el proveedor para solicitar una aclaración sobre una devolución?", "todas": ["92"], "pagina": 9},
    {"p": "¿En cuántos días debe el transportista entregar la mercancía al proveedor?", "todas": ["30"], "pagina": 8},
    {"p": "¿Dónde se publica el aviso de devolución?", "todas": ["provecomer"], "pagina": 2},
    {"p": "¿Qué debe llevar el transportista para recoger la mercancía?", "todas": ["carta", "identificaci"], "pagina": 5},
    {"p": "¿Qué ocurre si el proveedor no acepta la mercancía que le entrega el transportista autorizado?", "alguna": ["5 días", "cinco días"], "pagina": 8},
    {"p": "¿Cuál es la política de devoluciones para un cliente que compra una televisión?", "sin_respuesta": True},
    {"p": "¿Cuál es el capital social de Comercial Mexicana?", "sin_respuesta": True},
    {"p": "¿Cuánto son 12+13?", "sin_respuesta": True},
    {"p": "¿Cuál es el horario de recolección en Tiendas para abarrotes?", "todas": ["12:00"], "pagina": 4, "conocida": True},
]


def normalizar(texto):
    return (texto or "").lower().replace("\u00a0", " ").replace(" %", "%")


def paginas_citadas(texto):
    nums = set()
    patron = r"p[áa]gs?\.?\s*((?:\d+(?:\s*(?:,|y|-|–)\s*)?)+)"
    for m in re.finditer(patron, texto, flags=re.IGNORECASE):
        nums.update(int(n) for n in re.findall(r"\d+", m.group(1)))
    return nums


def preguntar(pregunta, indice):
    for intento in range(2):
        try:
            return rag.responder(pregunta, indice)
        except Exception as e:
            cuota = "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)
            if intento == 0 and cuota:
                print("   (cuota alcanzada: espero 60 s y reintento)")
                time.sleep(60)
                continue
            return f"ERROR: {e}", []
    return "ERROR", []


def marca(valor):
    return "-" if valor is None else ("✅" if valor else "❌")


def main():
    seleccion = {int(a) for a in sys.argv[1:]}  # p. ej.: python eval.py 1 3 16
    indice = rag.cargar_o_crear_indice(rag.resolver_ruta(PDF))
    filas = []

    for n, c in enumerate(CASOS, start=1):
        if seleccion and n not in seleccion:
            continue
        print(f"[{n}/{len(CASOS)}] {c['p']}")
        respuesta, fragmentos = preguntar(c["p"], indice)
        respuesta = respuesta or ""
        error = respuesta.startswith("ERROR")
        texto = normalizar(respuesta)

        if error:
            ok_resp = ok_cita = ok_busq = None
        elif c.get("sin_respuesta"):
            ok_resp = "no encuentro eso en el documento" in texto
            ok_cita = ok_busq = None
        else:
            todas = all(normalizar(k) in texto for k in c.get("todas", []))
            alguna = not c.get("alguna") or any(normalizar(k) in texto for k in c["alguna"])
            ok_resp = todas and alguna
            esperadas = c["pagina"] if isinstance(c["pagina"], list) else [c["pagina"]]
            ok_cita = any(p in paginas_citadas(respuesta) for p in esperadas)
            ok_busq = any(p in {f["pagina"] for f in fragmentos} for p in esperadas)

        filas.append((n, c, ok_resp, ok_cita, ok_busq, respuesta, error))
        time.sleep(PAUSA)

    print("\n" + "=" * 70)
    print(f"{'#':>2}  {'Resp':<5}{'Cita':<5}{'Búsq':<5}  Pregunta")
    for n, c, r, ci, b, _, error in filas:
        celdas = ("⚠️", "⚠️", "⚠️") if error else (marca(r), marca(ci), marca(b))
        etiqueta = " (limitación conocida)" if c.get("conocida") else ""
        print(f"{n:>2}  {celdas[0]:<5}{celdas[1]:<5}{celdas[2]:<5}  {c['p'][:60]}{etiqueta}")

    validas = [f for f in filas if not f[6] and not f[1].get("conocida")]
    con_dato = [f for f in validas if not f[1].get("sin_respuesta")]
    sin_resp = [f for f in validas if f[1].get("sin_respuesta")]
    con_error = [f for f in filas if f[6]]

    print("\nRESUMEN (sin contar errores de la API ni la limitación conocida)")
    print(f"  Respuestas correctas:       {sum(f[2] for f in con_dato)}/{len(con_dato)}")
    print(f"  Páginas citadas bien:       {sum(f[3] for f in con_dato)}/{len(con_dato)}")
    print(f"  Página recuperada (búsq.):  {sum(f[4] for f in con_dato)}/{len(con_dato)}")
    print(f"  Preguntas sin respuesta bien rechazadas: {sum(f[2] for f in sin_resp)}/{len(sin_resp)}")
    if con_error:
        print(f"  No evaluadas por error de la API: {', '.join(str(f[0]) for f in con_error)}")

    fallos = [f for f in filas if not f[6] and (f[2] is False or f[3] is False)]
    if fallos:
        print("\nDETALLE DE FALLOS")
        for n, c, _, _, _, respuesta, _ in fallos:
            print(f"\n- #{n} {c['p']}\n  Respondió: {respuesta[:300]}")

if __name__ == "__main__":
    main()