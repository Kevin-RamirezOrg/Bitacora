"""Comprobaciones de la web con todo simulado.  Uso: python3 tests/web_checks.py [nombre ...]"""
import sys, json, time
from web import abrir, ndjson, ROUTES, now, d, BASE

CHECKS = {}
def check(f): CHECKS[f.__name__] = f; return f
def kell(pg): pg.click('.tab[data-view="assistant"]'); pg.wait_for_timeout(700)
def contraste(pg, selector, pseudo=None):
    """Contraste WCAG entre el color del texto (o del pseudo-elemento) y el fondo visible detrás."""
    return pg.evaluate("""([sel, pseudo]) => {
      const el = document.querySelector(sel); const cs = getComputedStyle(el, pseudo || undefined);
      const rgb = c => (c.match(/[\\d.]+/g) || []).map(Number);
      const lum = ([r,g,b]) => { const f = v => { v/=255; return v<=0.03928 ? v/12.92 : ((v+0.055)/1.055)**2.4; }; return 0.2126*f(r)+0.7152*f(g)+0.0722*f(b); };
      let bg = null, n = el; while (n && n.nodeType === 1) { const c = rgb(getComputedStyle(n).backgroundColor); if (c.length >= 3 && (c[3] === undefined || c[3] > 0.99)) { bg = c; break; } n = n.parentElement; }
      const a = lum(rgb(cs.color)), b = lum(bg || [0,0,0]); return (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05); }""", [selector, pseudo])

@check
def markdown_en_respuestas(pg_):
    with abrir() as pg:
        kell(pg)
        html = pg.evaluate("[...document.querySelectorAll('.msg.ia > .txt')].map(e => e.innerHTML)")
        md = [x for x in html if '<strong>combiner</strong>' in x]
        assert md and '<li>' in md[0], html
        assert '**' not in md[0]
        assert not pg.errs, pg.errs

@check
def placeholder_legible(pg_):
    for prefs in ({}, {'scheme':'light'}, {'ls':{'bitacora.palette':'uva'}}, {'scheme':'light','ls':{'bitacora.palette':'uva'}}):
        with abrir(prefs=prefs) as pg:
            kell(pg)
            c = contraste(pg, '#chatIn', '::placeholder')
            assert c >= 4.5, (prefs, c)

@check
def detener_envio(pg_):
    rutas = {'/asistente/mensaje': lambda r: None}  # nunca responde: simula un modelo colgado
    with abrir(rutas=rutas) as pg:
        kell(pg)
        pg.fill('#chatIn', 'crea una tarea'); pg.click('.send'); pg.wait_for_timeout(300)
        assert pg.get_attribute('.send', 'aria-label') == 'Detener'
        pg.click('.send'); pg.wait_for_timeout(400)
        assert 'Envío detenido' in pg.inner_text('.msg.err'), pg.inner_text('.chat-log')
        assert pg.get_attribute('.send', 'aria-label') == 'Enviar'
        assert not pg.errs, pg.errs

@check
def convertir_pide_confirmacion(pg_):
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300); pg.click('text=Fundamentos de Big Data'); pg.wait_for_timeout(300)
        pg.click('[aria-label="Opciones de Apuntes semana 7"]'); pg.wait_for_timeout(300)
        pg.click('text=Convertir a Markdown'); pg.wait_for_timeout(700)
        assert 'no se puede recuperar' in pg.inner_text('.sheet'), pg.inner_text('.sheet')
        assert not pg.errs, pg.errs

@check
def copia_sin_conexion(pg_):
    with abrir() as pg:  # sesión recordada por primera vez: aún sin copia, pero queda marcada para la próxima
        assert not pg.evaluate("window.__persist"), 'no debe activarse sin la marca'
        assert pg.evaluate("localStorage.getItem('bitacora.offline')") == '1'
    with abrir(prefs={'ls':{'bitacora.temp':'1'}}) as pg:  # sesión temporal (PC ajena): nada en disco
        assert not pg.evaluate("window.__persist")
        assert pg.evaluate("localStorage.getItem('bitacora.offline')") is None
    with abrir(prefs={'ls':{'bitacora.offline':'1'}}) as pg:
        assert pg.evaluate("window.__persist") is True
        pg.click('.tab[data-view="settings"]'); pg.wait_for_timeout(300)
        assert 'Copia sin conexión activa' in pg.inner_text('#screen')
        pg.evaluate("window.__fromCache = true; window.__emitir()"); pg.wait_for_timeout(200)
        assert 'ves la copia guardada' in pg.inner_text('#screen')
        pg.click('text=Bloquear ahora'); pg.wait_for_timeout(400)
        assert 'se perdería' in pg.inner_text('.sheet')
        pg.add_init_script("localStorage.removeItem('bitacora.offline')")  # el arnés la vuelve a poner en cada carga
        pg.click('text=Bloquear igual'); pg.wait_for_timeout(1200)
        assert pg.evaluate("sessionStorage.getItem('copiaBorrada')") == '1', 'debe borrar la copia local'
        assert not pg.errs, pg.errs

@check
def busqueda_y_codigo(pg_):
    with abrir() as pg:
        assert pg.evaluate("typeof window.hljs") == 'undefined', 'highlight.js no debe cargarse al inicio'
        pg.click('text=Buscar en tus notas'); pg.wait_for_timeout(300)
        pg.fill('#searchIn', 'hdfs'); pg.wait_for_timeout(400)
        assert 'Apuntes semana 7' in pg.inner_text('#screen'), pg.inner_text('#screen')
        pg.fill('#searchIn', 'mapper'); pg.wait_for_timeout(400)
        pg.click('text=wordcount.py'); pg.wait_for_timeout(900)
        assert pg.evaluate("typeof window.hljs") == 'object', 'highlight.js se carga al abrir código'
        assert 'hljs-keyword' in pg.inner_html('.code-wrap pre'), pg.inner_html('.code-wrap pre')[:300]
        assert not pg.errs, pg.errs

@check
def service_worker_guarda_librerias(pg_):
    from web import BASE
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_context().new_page()
        pg.goto(BASE); pg.evaluate("navigator.serviceWorker.ready.then(() => 1)"); pg.wait_for_timeout(1500)
        claves = pg.evaluate("caches.open('bitacora-v2').then(c => c.keys()).then(ks => ks.map(k => new URL(k.url).pathname + new URL(k.url).search))")
        b.close()
    for esperado in ['/', '/lib/firebase-firestore-compat.js?v=10.12.2', '/lib/marked.min.js?v=12.0.2', '/lib/highlight.min.js?v=11.9.0', '/manifest.webmanifest']:
        assert esperado in claves, (esperado, claves)

DESLIZAR = """(dx) => { const el = document.querySelector('#screen'); const x0 = 200, y = 400;
  const t = x => new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
  el.dispatchEvent(new TouchEvent('touchstart', { touches: [t(x0)], changedTouches: [t(x0)], bubbles: true }));
  el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [t(x0 + dx)], bubbles: true })); }"""
vista = lambda pg: pg.evaluate("history.state && history.state.view || 'home'")

@check
def chat_pantalla_completa(pg_):
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        kell(pg)
        assert pg.evaluate("getComputedStyle(document.querySelector('.tabbar')).display") == 'none'
        pg.click('.chat-back'); pg.wait_for_timeout(400)
        assert vista(pg) == 'files', vista(pg)
        assert pg.evaluate("getComputedStyle(document.querySelector('.tabbar')).display") != 'none'
        assert not pg.errs, pg.errs

@check
def deslizar_entre_secciones(pg_):
    with abrir() as pg:
        orden = []
        for _ in range(4): pg.evaluate(DESLIZAR, -160); pg.wait_for_timeout(350); orden.append(vista(pg))
        assert orden == ['files', 'assistant', 'panel', 'settings'], orden
        pg.evaluate(DESLIZAR, -160); pg.wait_for_timeout(300); assert vista(pg) == 'settings'
        pg.evaluate(DESLIZAR, 160); pg.wait_for_timeout(350); assert vista(pg) == 'panel'
        pg.evaluate(DESLIZAR, 40); pg.wait_for_timeout(300); assert vista(pg) == 'panel', 'un gesto corto no cambia de sección'
        assert not pg.errs, pg.errs

@check
def paleta_noche(pg_):
    with abrir() as pg:
        pg.click('.tab[data-view="settings"]'); pg.wait_for_timeout(400)
        assert pg.evaluate("document.documentElement.getAttribute('data-palette')") in (None, 'pizarra')
        pg.click('.pal:has-text("Noche")'); pg.wait_for_timeout(300)
        assert pg.evaluate("document.documentElement.getAttribute('data-palette')") == 'noche'
        assert pg.evaluate("getComputedStyle(document.body).backgroundColor") == 'rgb(19, 19, 20)'
        pg.click('.pal:has-text("Pizarra")'); pg.wait_for_timeout(300)
        assert pg.evaluate("getComputedStyle(document.body).backgroundColor") == 'rgb(28, 39, 35)'
        assert not pg.errs, pg.errs

@check
def modo_voz(pg_):
    with abrir() as pg:
        kell(pg); pg.click('[aria-label="Conversación por voz con Kell"]'); pg.wait_for_timeout(600)
        assert 'Hablemos, Kevin' in pg.inner_text('.conv')
        assert len(pg.query_selector_all('.conv-bar .conv-btn')) == 3
        pg.click('[aria-label="Subtítulos"]'); pg.wait_for_timeout(200)
        assert pg.get_attribute('[aria-label="Subtítulos"]', 'aria-pressed') == 'true'
        pg.click('[aria-label="Terminar conversación"]'); pg.wait_for_timeout(400)
        assert not pg.query_selector('.conv')
        assert not pg.errs, pg.errs

@check
def urgente_marcar_tarea(pg_):
    vistas = []
    def tarea(route):
        vistas.append(json.loads(route.request.post_data))
        route.fulfill(body=json.dumps({'ok': True}), content_type='application/json', headers={'Access-Control-Allow-Origin': '*'})
    with abrir(rutas={'/hoy/tarea': tarea}) as pg:
        filas = pg.query_selector_all('.urg'); assert filas, 'Urgente debe listar tareas'
        alto = pg.evaluate("document.querySelector('.urg').getBoundingClientRect().height"); assert alto <= 72, alto
        assert pg.evaluate("document.querySelector('.urg-chk').getBoundingClientRect().width") >= 44
        pg.click('.urg-chk'); pg.wait_for_timeout(500)
        assert vistas and vistas[0]['completada'] is True and vistas[0]['tarea'], vistas
        assert pg.get_attribute('.urg-chk', 'aria-pressed') == 'true', 'sigue visible y marcada para poder desmarcar'
        pg.click('.urg-chk'); pg.wait_for_timeout(500)
        assert vistas[1]['completada'] is False
        assert not pg.errs, pg.errs

@check
def practicar_desde_repasos(pg_):
    enviados = []
    def mensaje(route):
        enviados.append(json.loads(route.request.post_data)['texto'])
        ndjson(route, [{'fin': {'usuario': {'id': 90, 'rol': 'usuario', 'texto': enviados[-1], 'creado': now}, 'asistente': {'id': 91, 'rol': 'asistente', 'texto': 'Empecemos.', 'creado': now, 'datos': {'resultados': []}}, 'chat': {'id': 1}}}])
    with abrir(rutas={'/asistente/mensaje': mensaje}) as pg:
        pg.click('.tab[data-view="panel"]'); pg.wait_for_timeout(500)
        pg.click('.rp-go'); pg.wait_for_timeout(1500)
        assert vista(pg) == 'assistant'
        assert enviados and enviados[0].startswith('Practicar '), enviados
        assert not pg.errs, pg.errs

@check
def reintentar_repite_identificador(pg_):
    ids = []
    def mensaje(route):
        ids.append(json.loads(route.request.post_data).get('peticion'))
        if len(ids) == 1: route.abort()  # la conexión se corta en el primer intento
        else: ndjson(route, [{'fin': {'usuario': {'id': 90, 'rol': 'usuario', 'texto': 'x', 'creado': now}, 'asistente': {'id': 91, 'rol': 'asistente', 'texto': 'Listo.', 'creado': now, 'datos': {'resultados': []}}, 'chat': {'id': 1}}}])
    with abrir(rutas={'/asistente/mensaje': mensaje}) as pg:
        kell(pg)
        pg.fill('#chatIn', 'crea una tarea'); pg.click('.send'); pg.wait_for_timeout(800)
        pg.click('text=Reintentar'); pg.wait_for_timeout(800)
        assert len(ids) == 2 and ids[0] and ids[0] == ids[1], ids
        pg.fill('#chatIn', 'otra cosa'); pg.click('.send'); pg.wait_for_timeout(800)
        assert ids[2] and ids[2] != ids[0], ids

def _png_documento():
    """PNG sintético sin PIL: documento claro en perspectiva sobre fondo oscuro, con líneas
    interiores (como texto). Devuelve la ruta. Las esquinas reales son QUAD (relativas)."""
    import os, struct, tempfile, zlib
    W, H = 480, 600
    QUAD = [(0.18, 0.12), (0.85, 0.22), (0.78, 0.88), (0.10, 0.78)]
    Q = [(x * W, y * H) for x, y in QUAD]
    def dentro(x, y, poly):
        c = False; j = len(poly) - 1
        for i in range(len(poly)):
            xi, yi = poly[i]; xj, yj = poly[j]
            if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi): c = not c
            j = i
        return c
    def cerca_seg(x, y, a, b, d2max):
        ax, ay = a; bx, by = b; dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        px, py = ax + t * dx, ay + t * dy
        return (x - px) ** 2 + (y - py) ** 2 <= d2max
    lineas = []
    for i in range(9):
        t = 0.12 + i * 0.075
        lx = QUAD[0][0] + (QUAD[3][0] - QUAD[0][0]) * t; ly = QUAD[0][1] + (QUAD[3][1] - QUAD[0][1]) * t
        rx = QUAD[1][0] + (QUAD[2][0] - QUAD[1][0]) * t; ry = QUAD[1][1] + (QUAD[2][1] - QUAD[1][1]) * t
        lineas.append((((lx * W + 25), (ly * H)), ((rx * W - 30), (ry * H))))
    filas = []
    for y in range(H):
        fila = bytearray([0])
        for x in range(W):
            if dentro(x, y, Q):
                rgb = (120, 120, 120) if any(cerca_seg(x, y, a, b, 6.25) for a, b in lineas) else (238, 236, 228)
            else:
                rgb = (35, 38, 48)
            fila += bytes(rgb)
        filas.append(bytes(fila))
    def chunk(tipo, datos):
        c = struct.pack('>I', len(datos)) + tipo + datos
        return c + struct.pack('>I', zlib.crc32(tipo + datos) & 0xffffffff)
    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(b''.join(filas)))
           + chunk(b'IEND', b''))
    ruta = os.path.join(tempfile.gettempdir(), 'documento-prueba.png')
    open(ruta, 'wb').write(png)
    return ruta

@check
def imagen_a_pdf(pg_):
    import base64, os, tempfile
    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAgAAAAIAQMAAAD+wSzIAAAABlBMVEX///+/v7+jQ3Y5AAAADklEQVQI12P4AIX8EAgALgAD/aNpbtEAAAAASUVORK5CYII=')
    ruta = os.path.join(tempfile.gettempdir(), 'foto-prueba.png')
    open(ruta, 'wb').write(png)
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        pg.click('.fab'); pg.wait_for_timeout(400)
        pg.click('text=Imagen a PDF'); pg.wait_for_timeout(800)
        assert 'Imagen a PDF' in pg.inner_text('.sheet'), pg.inner_text('.sheet')
        assert pg.evaluate("typeof window.jspdf") == 'object', 'jsPDF se carga solo al abrir la herramienta'
        hoja = pg.inner_text('.sheet')
        assert 'El PDF se guarda en tu dispositivo' in hoja, hoja  # destino único: el dispositivo, sin guardado en la nube
        assert 'Guardar en' not in hoja, hoja  # ya no hay selector de destino
        assert not pg.query_selector('.fmt:has-text("Bitácora")'), 'sin opción de guardar en Bitácora'
        assert 'Filtro' not in hoja, hoja  # sin selector de filtro: las fotos van siempre en Original
        assert not pg.query_selector('.fmt:has-text("Documento")'), 'sin filtro Documento'
        assert not pg.query_selector('#pdfStorage'), 'la pantallita de almacenamiento ya no va en la hoja del PDF'
        # Fase 2: selector de calidad con Media predeterminada; cambiar a Ligera se recuerda
        assert pg.get_attribute('.fmt[data-q="media"]', 'aria-pressed') == 'true', 'Media es la calidad predeterminada'
        assert pg.get_attribute('.fmt[data-q="alta"]', 'aria-pressed') == 'false'
        pg.click('.fmt[data-q="ligera"]'); pg.wait_for_timeout(300)
        assert pg.get_attribute('.fmt[data-q="ligera"]', 'aria-pressed') == 'true', 'Ligera queda marcada'
        assert 'ideal para compartir' in pg.inner_text('.sheet'), 'junto al selector va la línea de uso de la calidad elegida'
        assert pg.evaluate("localStorage.getItem('bitacora.pdfcalidad')") == 'ligera', 'la calidad se guarda en localStorage'
        with pg.expect_file_chooser() as fc: pg.click('text=Galería')
        fc.value.set_files(ruta); pg.wait_for_timeout(600)
        assert pg.query_selector('.pdf-thumb'), 'la foto elegida aparece en la lista de páginas'
        assert 'Página 1' in pg.inner_text('.sheet')
        # Fase 2: editor de recorte — se abre, se arrastra una esquina y se aplica
        pg.click('button[aria-label="Recortar la foto 1"]'); pg.wait_for_timeout(900)
        assert 'Recortar foto 1' in pg.inner_text('.sheet'), pg.inner_text('.sheet')
        assert pg.query_selector('.pdf-crop-wrap canvas'), 'el editor muestra la foto en un lienzo'
        assert len(pg.query_selector_all('.pdf-crop-pt')) == 4, 'el editor tiene 4 esquinas arrastrables'
        esquina = pg.query_selector('.pdf-crop-pt').bounding_box()
        gx, gy = esquina['x'] + esquina['width'] / 2 + 6, esquina['y'] + esquina['height'] / 2 + 6  # se agarra un poco hacia adentro, como un dedo
        pg.mouse.move(gx, gy)
        pg.mouse.down(); pg.mouse.move(gx + 42, gy + 36, steps=5); pg.mouse.up()
        pg.wait_for_timeout(300)
        pg.click('.pdf-crop-btns button:has-text("Aplicar")'); pg.wait_for_timeout(900)
        assert 'Recortada' in pg.inner_text('.sheet'), 'la miniatura marca la foto como recortada'
        with pg.expect_download(timeout=20000) as dl: pg.click('text=Crear PDF')
        assert dl.value.suggested_filename.endswith('.pdf'), dl.value.suggested_filename
        pg.wait_for_timeout(400)
        assert not pg.evaluate("Object.values(window.__items || {}).some(x => x && x.format === 'pdf')"), 'el PDF no debe quedar guardado en la app'
        assert not pg.errs, pg.errs
    # Recorte automático: con un documento sintético detectable, al abrir el editor las
    # esquinas ya vienen propuestas (distintas de la foto entera) y se pueden aplicar
    ruta2 = _png_documento()
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        pg.click('.fab'); pg.wait_for_timeout(400)
        pg.click('text=Imagen a PDF'); pg.wait_for_timeout(800)
        with pg.expect_file_chooser() as fc: pg.click('text=Galería')
        fc.value.set_files(ruta2); pg.wait_for_timeout(600)
        pg.click('button[aria-label="Recortar la foto 1"]'); pg.wait_for_timeout(900)
        assert 'Recortar foto 1' in pg.inner_text('.sheet'), pg.inner_text('.sheet')
        assert pg.query_selector('#pdfCropDetectar'), 'el editor muestra el botón Detectar'
        assert 'Bordes detectados' in pg.inner_text('.sheet'), pg.inner_text('.sheet')  # propuso al abrir, sin recorte previo
        izq = pg.evaluate("parseFloat(document.querySelector('.pdf-crop-pt').style.left)")
        sup = pg.evaluate("parseFloat(document.querySelector('.pdf-crop-pt').style.top)")
        assert 5 < izq < 40 and 3 < sup < 35, (izq, sup)  # esquina sup-izq propuesta cerca de la real (18 %, 12 %), no la de la foto entera (0, 0)
        pg.click('.pdf-crop-btns button:has-text("Aplicar")'); pg.wait_for_timeout(900)
        assert 'Recortada' in pg.inner_text('.sheet'), 'la propuesta se aplica como recorte'
        assert not pg.errs, pg.errs

@check
def recorte_botones_y_ayuda(pg_):
    # Arreglo del 4 dic (capturas reales de Kevin): los 4 botones del editor de recorte
    # no cabían en una fila y «Aplicar» quedaba fuera de pantalla; además la hoja
    # obligaba a desplazar y la primera línea de la ayuda quedaba tapada por el borde
    # superior. Ahora los botones se reparten en 2×2 y la hoja cabe sin desplazar.
    ruta = _png_documento()
    for ancho in (390, 360):
        with abrir(w=ancho) as pg:
            pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
            pg.click('.fab'); pg.wait_for_timeout(400)
            pg.click('text=Imagen a PDF'); pg.wait_for_timeout(800)
            with pg.expect_file_chooser() as fc: pg.click('text=Galería')
            fc.value.set_files(ruta); pg.wait_for_timeout(600)
            pg.click('button[aria-label="Recortar la foto 1"]'); pg.wait_for_timeout(900)
            assert 'Recortar foto 1' in pg.inner_text('.sheet')
            cajas = pg.evaluate("""() => [...document.querySelectorAll('.pdf-crop-btns .btn')].map(b => {
              const r = b.getBoundingClientRect();
              return { t: b.textContent, left: r.left, right: r.right, top: r.top, h: r.height }; })""")
            assert len(cajas) == 4, cajas
            for c in cajas:
                assert c['left'] >= 0 and c['right'] <= ancho, ('botón fuera de pantalla', ancho, c)
                assert c['h'] >= 44, ('alto táctil de al menos 44px', c)
            filas = sorted({round(c['top']) for c in cajas})
            assert len(filas) == 2, ('los botones se reparten en 2 filas', ancho, filas, cajas)
            m = pg.evaluate("""() => { const sb = document.querySelector('.sheet-b');
              const p = document.querySelector('.pdf-crop-help');
              const rg = document.createRange(); rg.selectNodeContents(p);
              return { scrollH: sb.scrollHeight, clientH: sb.clientHeight,
                l1: rg.getClientRects()[0].top, sbTop: sb.getBoundingClientRect().top }; }""")
            assert m['scrollH'] <= m['clientH'] + 1, ('la hoja cabe sin desplazar', ancho, m)
            assert m['l1'] >= m['sbTop'] + 16, ('la primera línea de la ayuda se ve completa', ancho, m)
            assert not pg.errs, pg.errs

@check
def almacenamiento_en_inicio(pg_):
    with abrir() as pg:
        pg.wait_for_timeout(600)
        txt = pg.inner_text('#screen')
        assert 'Almacenamiento' in txt, txt
        assert 'de 1 GiB' in txt and 'quedan unos' in txt, txt  # cifras contra el 1 GiB de Firestore (Spark)
        assert txt.index('Urgente') < txt.index('Almacenamiento'), 'Urgente va primero y Almacenamiento queda como tira después (rediseño del 3 dic)'
        assert 'Firestore no muestra el total exacto' not in txt, 'el texto técnico de Firestore sale de la portada'
        assert pg.query_selector('.storage-strip'), 'Almacenamiento es una tira compacta'
        pg.click('.storage-strip'); pg.wait_for_timeout(400)
        hoja = pg.inner_text('.sheet')
        assert 'estimación según tus notas y archivos cargados' in hoja, hoja  # el detalle vive en la hoja que se abre al tocar la tira
        assert 'Firestore no muestra el total exacto' in hoja, hoja
        assert not pg.errs, pg.errs

@check
def urgente_pastillas(pg_):
    import copy, datetime
    from web import HOY
    hoy = datetime.date.today()
    f = lambda n: (hoy + datetime.timedelta(days=n)).isoformat()
    datos = copy.deepcopy(HOY); datos['hoy'] = hoy.isoformat()
    datos['tareas'] = [
        dict(HOY['tareas'][0], titulo='Informe de casos de uso con un título bastante largo', fecha=f(-25)),
        dict(HOY['tareas'][1], fecha=f(6)),
    ]
    with abrir(rutas={'/hoy': datos}) as pg:
        pg.wait_for_timeout(700)
        dues = pg.eval_on_selector_all('.urg .due', "els => els.map(e => e.textContent.trim())")
        assert 'hace 25 d' in dues, dues  # pastilla corta para lo atrasado
        assert 'en 6 d' in dues, dues     # y para lo próximo
        assert pg.query_selector('.urg.hot'), 'la fila más atrasada lleva la barra lateral de peligro'
        bg = pg.evaluate("getComputedStyle(document.querySelector('.urg .due.late')).backgroundColor")
        assert bg not in ('rgba(0, 0, 0, 0)', 'transparent'), bg  # la pastilla atrasada usa el fondo suave de peligro
        alto = pg.evaluate("document.querySelector('.urg .res-t b').getBoundingClientRect().height")
        assert alto > 24, alto  # el título largo respira a dos líneas, no se corta a una
        assert not pg.errs, pg.errs

@check
def panel_mejoras(pg_):
    with abrir() as pg:
        pg.click('.tab[data-view="panel"]'); pg.wait_for_timeout(600)
        assert pg.query_selector('.refresh-btn'), '«Actualizar» debe ser un botón pastilla, no un enlace'
        fondos = pg.eval_on_selector_all('.cls', "els => els.map(e => getComputedStyle(e).backgroundColor)")
        assert fondos and all(f not in ('rgba(0, 0, 0, 0)', 'transparent') for f in fondos), fondos  # todas las clases son subtarjetas
        tarjeta = pg.inner_text('.hoy-card')
        assert 'Siguiente:' not in tarjeta, tarjeta  # el dato ya no se duplica en el subtítulo
        assert 'la última termina' in tarjeta, tarjeta
        assert tarjeta.count('Siguiente') <= 1, tarjeta  # la pastilla aparece una sola vez
        assert pg.query_selector('.load-val'), 'el día pesado lleva su valor sobre la barra'
        assert 'entrega' in pg.inner_text('.load-val'), pg.inner_text('.load-val')
        assert pg.query_selector('.datechip'), 'el resumen de carga usa chips de fecha'
        assert not pg.errs, pg.errs

@check
def nueva_nota_sin_portapapeles_ni_teclado(pg_):
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        pg.click('.fab'); pg.wait_for_timeout(400)
        hoja = pg.inner_text('.sheet')
        assert 'Guardar en el portapapeles' not in hoja, hoja  # Kevin lo quitó de Nueva nota (sigue en Inicio)
        assert 'También puedes' in hoja and 'Nueva carpeta' in hoja and 'Imagen a PDF' in hoja and 'Subir archivo' in hoja, hoja
        assert pg.query_selector('.acts-grid .act-card'), 'las acciones van en rejilla de tarjetas'
        assert pg.query_selector('.sheet-handle'), 'la hoja lleva asa de arrastre'
        assert pg.input_value('#fName') == 'Sin título', 'el nombre ya viene definido por defecto'
        activo = pg.evaluate("document.activeElement && (document.activeElement.id || document.activeElement.tagName)")
        assert activo != 'fName', activo  # sin foco automático: el teclado no tapa las opciones
        assert pg.evaluate("getComputedStyle(document.querySelector('.fmt'), '::after').content") != 'none', 'el formato elegido lleva ✓'
        pg.click('.sheet-f .btn.primary'); pg.wait_for_timeout(1000)
        assert pg.input_value('#edTitle') == 'Sin título', 'la nota se crea con el nombre por defecto'
        assert not pg.errs, pg.errs

@check
def subir_archivo(pg_):
    import os, tempfile, time
    datos = bytes((i * 7 + 13) % 256 for i in range(1572864))  # 1,5 MB: base64 de 2.000.000 chars → 3 pedazos de 700.000
    ruta = os.path.join(tempfile.gettempdir(), 'archivo-prueba.bin')
    open(ruta, 'wb').write(datos)
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        pg.click('.fab'); pg.wait_for_timeout(400)
        hoja = pg.inner_text('.sheet')
        assert 'Subir archivo' in hoja, hoja
        assert 'Transcribir un audio a nota' not in hoja, 'la opción de audio a nota debe desaparecer de Nueva nota'
        with pg.expect_file_chooser() as fc: pg.click('text=Subir archivo')
        fc.value.set_files(ruta)
        ficha = None
        for _ in range(60):
            pg.wait_for_timeout(500)
            ficha = pg.evaluate("Object.entries(window.__items || {}).find(([,v]) => v && v.format === 'archivo') || null")
            if ficha: break
        assert ficha, 'la ficha del archivo debe crearse en items al terminar la subida'
        fid, fv = ficha
        assert fv['name'] == 'archivo-prueba.bin' and fv['size'] == len(datos), fv
        assert fv['chunks'] >= 3, fv
        assert pg.evaluate("Object.keys(window.__filedata || {}).length") == fv['chunks'], 'todos los pedazos quedan en filedata'
        assert pg.evaluate("Object.keys(window.__filedata || {}).every(k => k.startsWith(%s))" % json.dumps(fid + '_')), 'los pedazos usan ids deterministas <ficha>_<idx>'
        assert pg.evaluate("Object.values(window.__items || {}).every(v => !(v && 'file' in v && 'data' in v))"), 'ningún pedazo debe quedar en items'
        total = pg.evaluate("Object.values(window.__filedata || {}).reduce((a,d) => a + d.data.length, 0)")
        assert total == fv['storedBytes'], (total, fv['storedBytes'])
        pg.wait_for_timeout(600)
        # Abrirlo reconstruye el archivo: como es .bin se descarga, con el tamaño y el contenido exactos
        with pg.expect_download(timeout=20000) as dl: pg.click('text=archivo-prueba.bin')
        destino = os.path.join(tempfile.gettempdir(), 'archivo-descargado.bin')
        dl.value.save_as(destino)
        assert open(destino, 'rb').read() == datos, 'el archivo reconstruido debe ser idéntico al subido'
        # Su menú no ofrece Duplicar ni Convertir (no es una nota)
        pg.click('[aria-label="Opciones de archivo-prueba.bin"]'); pg.wait_for_timeout(400)
        menu = pg.inner_text('.sheet')
        assert 'Abrir / descargar' not in menu, menu
        lineas = [l.strip() for l in menu.splitlines()]
        assert 'Abrir' in lineas and 'Descargar' in lineas, menu
        assert 'Duplicar' not in menu and 'Convertir' not in menu, menu
        # «Descargar» del menú fuerza la descarga directa, con el contenido exacto
        with pg.expect_download(timeout=20000) as dl2: pg.click('.sheet >> text=Descargar')
        destino2 = os.path.join(tempfile.gettempdir(), 'archivo-descargado-menu.bin')
        dl2.value.save_as(destino2)
        assert open(destino2, 'rb').read() == datos, 'la descarga desde el menú debe ser idéntica al archivo subido'
        # El icono de descarga a la derecha de la fila descarga directo, sin abrir el menú ni la fila
        with pg.expect_download(timeout=20000) as dl3: pg.click('[aria-label="Descargar archivo-prueba.bin"]')
        destino3 = os.path.join(tempfile.gettempdir(), 'archivo-descargado-icono.bin')
        dl3.value.save_as(destino3)
        assert open(destino3, 'rb').read() == datos, 'la descarga desde el icono de la fila debe ser idéntica al archivo subido'
        pg.wait_for_timeout(400)
        pg.click('[aria-label="Opciones de archivo-prueba.bin"]'); pg.wait_for_timeout(400)
        # Eliminarlo borra la ficha y todos los pedazos
        pg.click('.sheet .act.danger'); pg.wait_for_timeout(400)
        pg.click('.sheet-f .btn.danger'); pg.wait_for_timeout(800)
        assert not pg.evaluate("Object.values(window.__items || {}).some(v => v && v.format === 'archivo')"), 'la ficha debe desaparecer'
        assert pg.evaluate("Object.keys(window.__filedata || {}).length") == 0, 'todos los pedazos deben borrarse'
        assert not pg.errs, pg.errs

@check
def compartir_enlace(pg_):
    # Compartir 🔗 (10 dic): alias «void» y 5 min por defecto, colisión automática a void2,
    # QR en la hoja, revocación, y página pública (404.html) con vista previa y descarga sin PIN.
    import os, tempfile
    contenido = 'Hola desde el enlace compartido\nsegunda línea\n'.encode()
    ruta = os.path.join(tempfile.gettempdir(), 'compartido.txt')
    open(ruta, 'wb').write(contenido)
    with abrir() as pg:
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        pg.click('.fab'); pg.wait_for_timeout(400)
        with pg.expect_file_chooser() as fc: pg.click('text=Subir archivo')
        fc.value.set_files(ruta)
        for _ in range(40):
            pg.wait_for_timeout(300)
            if pg.evaluate("Object.values(window.__items || {}).some(v => v && v.format === 'archivo')"): break
        pg.wait_for_timeout(600)
        # Primer enlace: alias y duración por defecto
        pg.click('[aria-label="Opciones de compartido.txt"]'); pg.wait_for_timeout(400)
        assert 'Compartir 🔗' in pg.inner_text('.sheet')
        pg.click('.sheet >> text=Compartir 🔗'); pg.wait_for_timeout(400)
        assert pg.input_value('#shareAlias') == 'void'
        assert pg.get_attribute('.share-durs .fmt[data-d="5m"]', 'aria-pressed') == 'true'
        pg.click('.sheet-f .btn.primary'); pg.wait_for_timeout(900)
        hoja = pg.inner_text('.sheet')
        assert '/void' in hoja and 'Vence en' in hoja, hoja
        assert pg.locator('.share-qr svg').count() == 1, 'debe mostrar el QR del enlace'
        share = pg.evaluate("window.__shares['void']")
        assert share and share['name'] == 'compartido.txt', share
        restante = share['expiresMs'] - int(time.time() * 1000)
        assert 4 * 60000 < restante <= 5 * 60000, restante
        assert pg.evaluate("Object.keys(window.__shareChunks).filter(k => k.startsWith('void/')).length") == share['chunks']
        pg.click('.sheet >> text=Cerrar'); pg.wait_for_timeout(400)
        # Segundo enlace con el mismo alias activo: pasa solo a void2, sin preguntar
        pg.click('[aria-label="Opciones de compartido.txt"]'); pg.wait_for_timeout(400)
        pg.click('.sheet >> text=Compartir 🔗'); pg.wait_for_timeout(400)
        pg.click('.sheet-f .btn.primary'); pg.wait_for_timeout(900)
        assert '/void2' in pg.inner_text('.sheet'), pg.inner_text('.sheet')
        assert pg.evaluate("Boolean(window.__shares['void2'])")
        # Revocar void2 borra su ficha y sus pedazos; void sigue activo
        pg.click('.sheet >> text=Revocar enlace'); pg.wait_for_timeout(700)
        assert not pg.evaluate("Boolean(window.__shares['void2'])")
        assert pg.evaluate("Object.keys(window.__shareChunks).filter(k => k.startsWith('void2/')).length") == 0
        assert pg.evaluate("Boolean(window.__shares['void'])")
        # Página pública sin PIN: se siembra el mismo shares y se abre 404.html?a=void
        semillas = pg.evaluate("JSON.stringify({s: window.__shares, c: window.__shareChunks})")
        datos = json.loads(semillas)
        pg.add_init_script("window.__seedShares = %s; window.__seedShareChunks = %s;" % (json.dumps(datos['s']), json.dumps(datos['c'])))
        # Sin service worker: si no, sirve las librerías reales de su caché y no el Firebase simulado
        pg.evaluate("navigator.serviceWorker.getRegistrations().then(rs => Promise.all(rs.map(r => r.unregister()))).then(() => caches.keys()).then(ks => Promise.all(ks.map(k => caches.delete(k))))")
        pg.goto(BASE + '404.html?a=void'); pg.wait_for_timeout(900)
        assert pg.inner_text('#nombre') == 'compartido.txt'
        assert 'Hola desde el enlace compartido' in pg.inner_text('#preview')
        with pg.expect_download(timeout=10000) as dl: pg.click('#descargar')
        destino = os.path.join(tempfile.gettempdir(), 'compartido-descargado.txt')
        dl.value.save_as(destino)
        assert open(destino, 'rb').read() == contenido, 'la descarga pública debe ser idéntica al archivo'
        # Alias inexistente/vencido: mensaje claro, sin botón de descarga
        pg.goto(BASE + '404.html?a=noexiste'); pg.wait_for_timeout(700)
        assert 'Enlace no disponible' in pg.inner_text('body')
        assert pg.locator('#descargar').count() == 0
        assert not pg.errs, pg.errs

@check
def botones_efectos(pg_):
    # Paquete del 7 dic: 1) presionable (:active con translateY), 2) éxito con ✓ (btnOk al
    # crear la nota), 3) carga dentro del botón (btnBusy en «Actualizar»); todo suavizado
    # con reduced-motion. Los helpers viven dentro del IIFE de la app: se ejercitan por la UI.
    import time as _t
    def hoy_lento(route):
        _t.sleep(1.6)
        route.fulfill(body=json.dumps(ROUTES['/hoy']), content_type='application/json', headers={'Access-Control-Allow-Origin': '*'})
    with abrir() as pg:
        css = pg.evaluate("""() => { let s = ''; for (const sh of document.styleSheets) {
          try { for (const r of sh.cssRules) s += r.cssText + '\\n'; } catch {} } return s; }""")
        assert '.btn:active' in css and 'translateY' in css, 'el CSS servido debe traer la regla :active presionable'
        assert 'prefers-reduced-motion' in css, 'el paquete debe respetar prefers-reduced-motion'
        td = pg.evaluate("getComputedStyle(document.querySelector('.refresh-btn')).transitionDuration")
        assert td != '0s', ('sin reduced-motion el botón sí transiciona', td)
        # Éxito con ✓: al pulsar «Crear nota» el botón muestra «✓ Creada» (con .is-ok y
        # contraste AA) durante la pausa breve, y luego la hoja se cierra y se abre el editor
        pg.click('.tab[data-view="files"]'); pg.wait_for_timeout(300)
        pg.click('.fab'); pg.wait_for_timeout(400)
        pg.click('.sheet-f .btn.primary')
        pg.wait_for_function("document.querySelector('.sheet-f .btn.primary')?.textContent.includes('✓')", timeout=3000)
        pg.wait_for_timeout(250)  # que termine el fundido de fondo (.15s) antes de medir el contraste
        mid = pg.evaluate("""() => { const b = document.querySelector('.sheet-f .btn.primary');
          return { txt: b.textContent, ok: b.classList.contains('is-ok'), dis: b.disabled }; }""")
        assert mid['txt'] == '✓ Creada' and mid['ok'] and mid['dis'], ('el botón debe mostrar el éxito', mid)
        c = contraste(pg, '.sheet-f .btn.primary')
        assert c >= 4.5, ('el texto sobre --ok debe mantener AA', c)
        pg.wait_for_selector('#edTitle', timeout=5000)
        assert pg.input_value('#edTitle') == 'Sin título', 'tras el ✓ la nota se abre en el editor'
        assert not pg.errs, pg.errs
    # btnBusy en «Actualizar»: spinner + deshabilitado durante el refresco, restaurado al
    # terminar. El estado intermedio se graba desde la propia página (un intervalo), porque
    # el route handler lento bloquea el hilo de Python y las lecturas llegan tarde.
    REC = """() => { window.__ev = [];
      setInterval(() => { const b = document.querySelector('.refresh-btn'); const spin = b && b.querySelector('.spin');
        window.__ev.push(b ? { dis: b.disabled, spin: !!spin, busy: b.getAttribute('aria-busy'),
          anim: spin ? getComputedStyle(spin).animationName : null, txt: b.textContent } : null); }, 30); }"""
    with abrir(rutas={'/hoy': hoy_lento}) as pg:
        pg.wait_for_selector('.refresh-btn', timeout=8000)
        pg.evaluate(REC)
        pg.click('.refresh-btn')
        pg.wait_for_timeout(4000)
        ev = pg.evaluate("window.__ev")
        ocupados = [e for e in ev if e and e['dis'] and e['spin'] and e['busy'] == 'true' and 'Actualizando…' in e['txt']]
        assert ocupados, ('durante el refresco el botón debe ir ocupado con spinner', ev[:8])
        fin2 = pg.evaluate("""() => { const b = document.querySelector('.refresh-btn');
          return b ? { dis: b.disabled, txt: b.textContent } : null; }""")
        assert fin2 and not fin2['dis'] and 'Actualizando' not in fin2['txt'], ('al terminar, el botón se restaura', fin2)
        assert not pg.errs, pg.errs
    # Con movimiento reducido: sin transiciones en los botones y el spinner no gira,
    # pero el estado ocupado se sigue viendo (deshabilitado y con su texto)
    with abrir(prefs={'motion': 'reduce'}, rutas={'/hoy': hoy_lento}) as pg:
        pg.wait_for_selector('.refresh-btn', timeout=8000)
        td = pg.evaluate("getComputedStyle(document.querySelector('.refresh-btn')).transitionDuration")
        assert td in ('0s', '0s, 0s, 0s'), ('sin transiciones con reduced-motion', td)
        pg.evaluate(REC)
        pg.click('.refresh-btn')
        pg.wait_for_timeout(4000)
        ev = pg.evaluate("window.__ev")
        ocupados = [e for e in ev if e and e['dis'] and e['spin'] and 'Actualizando…' in e['txt']]
        assert ocupados, ('con reduced-motion el botón también se marca ocupado', ev[:8])
        assert all(e['anim'] == 'none' for e in ocupados), ('el spinner no debe girar con reduced-motion', ocupados[:2])
        assert not pg.errs, pg.errs

if __name__ == '__main__':
    fallos = 0
    for n in (sys.argv[1:] or CHECKS):
        try: CHECKS[n](None); print('ok  ', n)
        except Exception as e: fallos += 1; print('FALLA', n, '→', str(e)[:600])
    sys.exit(1 if fallos else 0)
