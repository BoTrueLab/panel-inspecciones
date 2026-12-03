"""Pestañas «Resumen» (panel), «Configuración» y «Catálogo» de la hoja de registro.

Un único modelo de celdas (layout()) sirve para:
- add_panel(wb): añadirlas a la plantilla .xlsx (gen_plantilla.py).
- instalador(): el workflow de n8n «Inspecciones · Instalar panel» que las crea en la hoja de Google ya en uso.
  Se ejecuta a mano. Se puede repetir: rehace Resumen, pero NO toca Configuración ni Catálogo si ya existen,
  y añade la columna Cliente a Producción/Seguridad solo si falta.

Las fórmulas localizan cada columna por su cabecera (INDEX/MATCH), así que no dependen de la posición, y cuentan por
la columna Fecha como TEXTO («2026-11-24»): el flujo 2 escribe las filas en modo RAW.
"""
import json
import sys
import uuid
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from esquema import LISTAS, CATALOGO_INICIAL

ROJO, GRIS, AZUL, AMARILLO = 'A20000', '595959', '1F497D', 'FFF2CC'
NIVEL_COLOR = {'Trivial': 'C6EFCE', 'Tolerable': 'E2EFDA', 'Moderado': 'FFEB9C', 'Importante': 'F8CBAD', 'Intolerable': 'FF7C80'}
ALERTA_INICIAL = '34600000000'
RESERVA = 15   # filas reservadas para cada lista dinámica (categorías, clientes)


def col(hoja, cab):
    """Columna `cab` de la pestaña `hoja`, localizada por la cabecera (filas 2-5000)."""
    return f"INDEX('{hoja}'!$A$2:$BZ$5000,0,MATCH(\"{cab}\",'{hoja}'!$A$1:$BZ$1,0))"


def layout():
    R = {'cells': {}, 'widths': {'A': 20, 'B': 260, 'C': 90, 'D': 20, 'E': 260, 'F': 90}, 'merges': [], 'freeze': 0}
    c = R['cells']

    def put(ref, v, **st):
        c[ref] = (v, st)

    put('B1', 'PANEL DE INSPECCIONES · FERRONOL', size=15, bold=True, color=ROJO)
    put('B2', 'Se actualiza solo. Cambia las celdas amarillas para ver otro mes o un solo cliente.', size=9, color='7F7F7F')
    put('B4', 'Año', bold=True); put('C4', '=YEAR(TODAY())', bold=True, fill=AMARILLO, align='CENTER', border=True)
    put('B5', 'Mes (1-12)', bold=True); put('C5', '=MONTH(TODAY())', bold=True, fill=AMARILLO, align='CENTER', border=True)
    put('B6', 'Cliente (vacío = todos)', bold=True); put('C6', '', bold=True, fill=AMARILLO, align='CENTER', border=True)
    put('E4', 'Mes consultado', size=9, color='7F7F7F'); put('F4', '=C4&"-"&TEXT(C5,"00")', size=9, color='7F7F7F', align='CENTER')
    MES, CLI = '$F$4&"*"', 'IF($C$6="","<>§",$C$6)'

    def cuenta(h, *pares):
        extra = ''.join(f',{col(h, k)},{v}' for k, v in pares)
        return f'=COUNTIFS({col(h, "Fecha")},{MES},{col(h, "Cliente")},{CLI}{extra})'

    def todos(h):
        return (f'=COUNTIFS({col(h, "Estado")},"Abierto",{col(h, "Cliente")},{CLI})'
                f'+COUNTIFS({col(h, "Estado")},"Pendiente",{col(h, "Cliente")},{CLI})')

    def bloque(fila, cl, cv, titulo, color, filas):
        put(f'{cl}{fila}', titulo, bold=True, color='FFFFFF', fill=color)
        put(f'{cv}{fila}', '', fill=color)
        for i, (etq, f) in enumerate(filas, 1):
            put(f'{cl}{fila + i}', etq, border=True, fill=NIVEL_COLOR.get(etq))
            put(f'{cv}{fila + i}', f, bold=True, align='CENTER', border=True)
        return fila + len(filas) + 2

    def dinamico(fila, cl, cv, titulo, color, h, cab):
        """Lista que se rellena sola con los valores del mes (p. ej. categorías o clientes) y su recuento."""
        put(f'{cl}{fila}', titulo, bold=True, color='FFFFFF', fill=color)
        put(f'{cv}{fila}', '', fill=color)
        a, b = fila + 1, fila + RESERVA
        put(f'{cl}{a}', f'=IFERROR(SORT(UNIQUE(FILTER({col(h, cab)},LEFT({col(h, "Fecha")},7)=$F$4,'
                        f'({col(h, cab)}<>"")*(($C$6="")+({col(h, "Cliente")}=$C$6))))),"Sin reportes")')
        put(f'{cv}{a}', f'=ARRAYFORMULA(IF(({cl}{a}:{cl}{b}="")+({cl}{a}:{cl}{b}="Sin reportes"),"",'
                        f'COUNTIFS({col(h, "Fecha")},{MES},{col(h, cab)},{cl}{a}:{cl}{b},{col(h, "Cliente")},{CLI})))',
            bold=True, align='CENTER')
        return b + 2

    P, S = 'Producción', 'Seguridad'
    fp = bloque(8, 'B', 'C', 'PRODUCCIÓN · mes consultado', ROJO, [
        ('Reportes del mes', cuenta(P)),
        ('Abiertos', cuenta(P, ('Estado', '"Abierto"'))),
        ('Cerrados', cuenta(P, ('Estado', '"Cerrado"'))),
        ('Pendientes', cuenta(P, ('Estado', '"Pendiente"'))),
        ('Con deficiencia', cuenta(P, ('Deficiencia', '"Sí"'))),
        ('Por revisar (Revisar = Sí)', cuenta(P, ('Revisar', '"Sí"'))),
        ('Abiertos o pendientes (todos los meses)', todos(P)),
    ])
    fp = dinamico(fp, 'B', 'C', 'Producción por categoría', ROJO, P, 'Categoria_Informe')
    fp = dinamico(fp, 'B', 'C', 'Producción por cliente', ROJO, P, 'Cliente')
    fs = bloque(8, 'E', 'F', 'SEGURIDAD · mes consultado', AZUL, [
        ('Reportes del mes', cuenta(S)),
        ('Abiertos', cuenta(S, ('Estado', '"Abierto"'))),
        ('Cerrados', cuenta(S, ('Estado', '"Cerrado"'))),
        ('Avisos enviados a prevención', cuenta(S, ('Alerta_Enviada', '"Sí"'))),
        ('Trabajos paralizados', cuenta(S, ('Trabajo_Paralizado', '"Sí"'))),
        ('Por revisar (Revisar = Sí)', cuenta(S, ('Revisar', '"Sí"'))),
        ('Abiertos o pendientes (todos los meses)', todos(S)),
    ])
    fs = bloque(fs, 'E', 'F', 'Seguridad por nivel de riesgo', AZUL,
                [(k, cuenta(S, ('Nivel_Riesgo', f'"{k}"'))) for k in LISTAS['Nivel_Riesgo']])
    fs = bloque(fs, 'E', 'F', 'Seguridad por tipo de hallazgo', AZUL,
                [(k, cuenta(S, ('Tipo_Hallazgo', f'"{k}"'))) for k in LISTAS['Tipo_Hallazgo']])
    fs = dinamico(fs, 'E', 'F', 'Seguridad por cliente', AZUL, S, 'Cliente')
    fila = max(fp, fs)
    put(f'B{fila}', 'Para ver el detalle de cada reporte usa los filtros de las pestañas Producción y Seguridad '
                    '(Datos → Crear vista de filtro). Ej.: Estado = Abierto, o Revisar = Sí.', size=9, color='7F7F7F')
    R['merges'].append(f'B{fila}:F{fila}')

    # Configuración
    C = {'cells': {}, 'widths': {'A': 170, 'B': 300, 'C': 520}, 'merges': [], 'freeze': 1}
    for i, h in enumerate(('Parámetro', 'Valor', 'Qué es')):
        C['cells'][f'{"ABC"[i]}1'] = (h, {'bold': True, 'color': 'FFFFFF', 'fill': ROJO, 'border': True})
    C['cells']['A2'] = ('ALERTA_NUMEROS', {'bold': True, 'border': True})
    C['cells']['B2'] = (ALERTA_INICIAL, {'fill': AMARILLO, 'border': True, 'text': True})
    C['cells']['C2'] = ('Teléfonos que reciben el aviso de seguridad (riesgo Importante o Intolerable). Con prefijo de país, '
                        'sin «+» ni espacios. Varios: separados por comas, p. ej. 34600111222, 34600333444. '
                        'El cambio se aplica en unos 2 minutos.', {'border': True, 'wrap': True})
    C['cells']['A4'] = ('Cambia solo la columna «Valor». No renombres esta pestaña ni la columna «Parámetro».',
                        {'size': 9, 'color': '7F7F7F'})

    # Catálogo
    K = {'cells': {}, 'widths': {'A': 110, 'B': 170, 'C': 300, 'D': 520}, 'merges': [], 'freeze': 1, 'tipo_lista': True}
    for i, h in enumerate(('Tipo', 'Cliente', 'Valor', 'Descripción')):
        K['cells'][f'{"ABCD"[i]}1'] = (h, {'bold': True, 'color': 'FFFFFF', 'fill': ROJO, 'border': True})
    filas = [('Cliente', '', n, d) for n, d in CATALOGO_INICIAL['clientes']]
    for cli, zs in CATALOGO_INICIAL['zonas'].items():
        filas += [('Zona', cli, z, '') for z in zs]
    filas += [('Categoría', cli, n, d) for cli, n, d in CATALOGO_INICIAL['categorias']]
    for r, fila_ in enumerate(filas, 2):
        for i, v in enumerate(fila_):
            K['cells'][f'{"ABCD"[i]}{r}'] = (v, {'wrap': i == 3})
    return {'Resumen': R, 'Configuración': C, 'Catálogo': K}


# ------------------------------------------------------------------------------------------- .xlsx (plantilla)
def add_panel(wb):
    thin = Side(style='thin', color='BFBFBF')
    for idx, (hoja, d) in enumerate(layout().items()):
        ws = wb.create_sheet(hoja, idx)
        ws.sheet_view.showGridLines = hoja == 'Catálogo'
        for colx, px in d['widths'].items():
            ws.column_dimensions[colx].width = round(px / 7)
        for ref, (v, st) in d['cells'].items():
            cell = ws[ref]
            cell.value = v
            cell.font = Font(bold=st.get('bold', False), size=st.get('size', 10), color=st.get('color', '000000'))
            cell.alignment = Alignment(horizontal=st.get('align', 'left').lower(), vertical='center', wrap_text=st.get('wrap', False))
            if st.get('fill'):
                cell.fill = PatternFill('solid', fgColor=st['fill'])
            if st.get('border'):
                cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            if st.get('text'):
                cell.number_format = '@'
        for m in d['merges']:
            ws.merge_cells(m)
        if d.get('freeze'):
            ws.freeze_panes = 'A2'


# ------------------------------------------------------------------------------- workflow instalador (n8n)
def instalador(sheet_id, cred):
    lay = layout()
    API = "https://sheets.googleapis.com/v4/spreadsheets/"
    planificar_js = """
const LAY = """ + json.dumps({h: {'cells': {r: v for r, (v, st) in d['cells'].items()}} for h, d in lay.items()}, ensure_ascii=False) + """;
const props = $('Leer pestañas').first().json.sheets.map(s => s.properties);
const titulos = props.map(p => p.title);
const faltan = ['Resumen', 'Configuración', 'Catálogo'].filter(t => !titulos.includes(t));
const cabs = {};
for (const vr of ($input.first().json.valueRanges || [])) {
  const hoja = vr.range.split('!')[0].replace(/^'|'$/g, '');
  cabs[hoja] = (vr.values && vr.values[0]) || [];
}
const letra = n => { let s = ''; n++; while (n > 0) { const m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = Math.floor((n - 1) / 26); } return s; };
const struct = [], data = [], insertado = {};
faltan.forEach((t, i) => struct.push({ addSheet: { properties: { title: t, index: i } } }));
for (const hoja of ['Producción', 'Seguridad']) {
  const h = cabs[hoja] || [];
  if (!h.length || h.includes('Cliente')) continue;
  const p = props.find(x => x.title === hoja);
  const pos = h.indexOf('Telefono') >= 0 ? h.indexOf('Telefono') + 1 : h.length;
  struct.push({ insertDimension: { range: { sheetId: p.sheetId, dimension: 'COLUMNS', startIndex: pos, endIndex: pos + 1 }, inheritFromBefore: true } });
  data.push({ range: `'${hoja}'!${letra(pos)}1`, values: [['Cliente']] });
  insertado[hoja] = pos;
}
// Separador de argumentos según la configuración regional de la hoja (español y la mayoría de idiomas europeos: «;»)
const locale = String((($('Leer pestañas').first().json.properties) || {}).locale || 'en_US');
const SEP = /^(en|ja|zh|ko|he|th|hi)/i.test(locale) ? ',' : ';';
const fx = v => {
  if (typeof v !== 'string' || !v.startsWith('=') || SEP === ',') return v;
  let out = '', enTexto = false;
  for (const ch of v) { if (ch === '"') enTexto = !enTexto; out += (ch === ',' && !enTexto) ? SEP : ch; }
  return out;
};
// Resumen siempre; Configuración y Catálogo solo si se acaban de crear (no pisar lo que haya cambiado el administrador)
for (const [hoja, d] of Object.entries(LAY)) {
  if (hoja !== 'Resumen' && !faltan.includes(hoja)) continue;
  if (hoja === 'Resumen' && titulos.includes('Resumen')) data.push({ range: `'Resumen'!A1:H120`, values: Array.from({ length: 120 }, () => Array(8).fill('')) });
  for (const [ref, v] of Object.entries(d.cells)) data.push({ range: `'${hoja}'!${ref}`, values: [[fx(v)]] });
}
return [{ json: { struct: { requests: struct }, hay_struct: struct.length > 0,
  values: { valueInputOption: 'USER_ENTERED', data }, faltan, insertado, cabs, locale, SEP } }];
"""
    formato_js = """
const LAY = """ + json.dumps({h: {'cells': {r: st for r, (v, st) in d['cells'].items()}, 'widths': d['widths'],
                                 'merges': d['merges'], 'freeze': d.get('freeze', 0), 'tipo_lista': d.get('tipo_lista', False)}
                             for h, d in lay.items()}, ensure_ascii=False) + """;
const plan = $('Planificar').first().json;
const hojas = {};
for (const s of $input.first().json.sheets) hojas[s.properties.title] = s.properties.sheetId;
const rgb = h => ({ red: parseInt(h.slice(0,2),16)/255, green: parseInt(h.slice(2,4),16)/255, blue: parseInt(h.slice(4,6),16)/255 });
const a1 = ref => { const c = ref.replace(/[0-9]/g,''), r = +ref.replace(/[A-Z]/g,''); let n = 0; for (const ch of c) n = n*26 + ch.charCodeAt(0) - 64; return [r-1, n-1]; };
const reqs = [];
for (const [hoja, d] of Object.entries(LAY)) {
  if (hoja !== 'Resumen' && !plan.faltan.includes(hoja)) continue;   // formato solo en pestañas nuevas (y siempre en Resumen)
  const sid = hojas[hoja];
  reqs.push({ updateSheetProperties: { properties: { sheetId: sid, gridProperties: { hideGridlines: hoja !== 'Catálogo', frozenRowCount: d.freeze } }, fields: 'gridProperties.hideGridlines,gridProperties.frozenRowCount' } });
  if (hoja === 'Resumen') reqs.push({ unmergeCells: { range: { sheetId: sid } } }, { repeatCell: { range: { sheetId: sid }, cell: { userEnteredFormat: {} }, fields: 'userEnteredFormat' } });
  for (const [c, px] of Object.entries(d.widths)) { const [, i] = a1(c + '1');
    reqs.push({ updateDimensionProperties: { range: { sheetId: sid, dimension: 'COLUMNS', startIndex: i, endIndex: i+1 }, properties: { pixelSize: px }, fields: 'pixelSize' } }); }
  for (const [ref, st] of Object.entries(d.cells)) {
    if (!Object.keys(st).length) continue;
    const [r, c] = a1(ref);
    const fmt = { textFormat: { bold: !!st.bold, fontSize: st.size || 10, foregroundColor: rgb(st.color || '000000') },
                  horizontalAlignment: st.align || 'LEFT', verticalAlignment: 'MIDDLE', wrapStrategy: st.wrap ? 'WRAP' : 'OVERFLOW_CELL' };
    if (st.fill) fmt.backgroundColor = rgb(st.fill);
    if (st.border) { const b = { style: 'SOLID', color: rgb('BFBFBF') }; fmt.borders = { top: b, bottom: b, left: b, right: b }; }
    if (st.text) fmt.numberFormat = { type: 'TEXT' };
    reqs.push({ repeatCell: { range: { sheetId: sid, startRowIndex: r, endRowIndex: r+1, startColumnIndex: c, endColumnIndex: c+1 }, cell: { userEnteredFormat: fmt }, fields: 'userEnteredFormat' } });
  }
  for (const m of d.merges) { const [a, b] = m.split(':'); const [r1, c1] = a1(a), [r2, c2] = a1(b);
    reqs.push({ mergeCells: { range: { sheetId: sid, startRowIndex: r1, endRowIndex: r2+1, startColumnIndex: c1, endColumnIndex: c2+1 }, mergeType: 'MERGE_ALL' } }); }
  if (d.tipo_lista) reqs.push({ setDataValidation: { range: { sheetId: sid, startRowIndex: 1, endRowIndex: 2000, startColumnIndex: 0, endColumnIndex: 1 },
    rule: { condition: { type: 'ONE_OF_LIST', values: ['Cliente', 'Zona', 'Categoría'].map(v => ({ userEnteredValue: v })) }, strict: false, showCustomUi: true } } });
}
// Zona y Categoria_Informe pasan a ser texto libre: quitar sus desplegables en el registro
for (const hoja of ['Producción', 'Seguridad']) {
  const h = (plan.cabs[hoja] || []).slice();
  if (plan.insertado[hoja] !== undefined) h.splice(plan.insertado[hoja], 0, 'Cliente');
  for (const cab of ['Zona', 'Categoria_Informe']) {
    const i = h.indexOf(cab);
    if (i >= 0) reqs.push({ setDataValidation: { range: { sheetId: hojas[hoja], startRowIndex: 1, endRowIndex: 5000, startColumnIndex: i, endColumnIndex: i+1 } } });
  }
}
return [{ json: { requests: reqs } }];
"""

    def nd(name, typ, ver, params, pos, **extra):
        n = {"id": str(uuid.uuid4()), "name": name, "type": typ, "typeVersion": ver, "position": pos, "parameters": params}
        n.update(extra)
        return n

    def http(name, method, url, pos, body=None):
        p = {"method": method, "url": url, "authentication": "predefinedCredentialType",
             "nodeCredentialType": "googleSheetsOAuth2Api", "options": {}}
        if body:
            p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
        return nd(name, "n8n-nodes-base.httpRequest", 4.2, p, pos, credentials=cred)

    SID = sheet_id
    nodes = [
        nd("Ejecutar", "n8n-nodes-base.manualTrigger", 1, {}, [0, 0]),
        http("Leer pestañas", "GET", f"={API}{SID}?fields=properties.locale,sheets.properties", [200, 0]),
        http("Leer cabeceras", "GET", f"={API}{SID}/values:batchGet?ranges=%27Producci%C3%B3n%27!1:1&ranges=Seguridad!1:1", [400, 0]),
        nd("Planificar", "n8n-nodes-base.code", 2, {"jsCode": planificar_js}, [600, 0]),
        nd("¿Cambios de estructura?", "n8n-nodes-base.if", 2, {
            "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                           "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.hay_struct }}", "rightValue": "",
                                           "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                           "combinator": "and"}, "options": {}}, [800, 0]),
        http("Crear pestañas y columna Cliente", "POST", f"={API}{SID}:batchUpdate", [1000, -120],
             body="={{ JSON.stringify($('Planificar').first().json.struct) }}"),
        http("Escribir contenido", "POST", f"={API}{SID}/values:batchUpdate", [1200, 0],
             body="={{ JSON.stringify($('Planificar').first().json.values) }}"),
        http("Leer pestañas (ids)", "GET", f"={API}{SID}?fields=sheets.properties", [1400, 0]),
        nd("Preparar formato", "n8n-nodes-base.code", 2, {"jsCode": formato_js}, [1600, 0]),
        http("Dar formato", "POST", f"={API}{SID}:batchUpdate", [1800, 0], body="={{ JSON.stringify($json) }}"),
        http("Comprobar resultado", "GET", f"={API}{SID}/values/Resumen!B4:F60", [2000, 0]),
    ]
    con = {}
    for a, b in zip(nodes, nodes[1:]):
        con[a["name"]] = {"main": [[{"node": b["name"], "type": "main", "index": 0}]]}
    lk = lambda n: {"node": n, "type": "main", "index": 0}
    con["¿Cambios de estructura?"] = {"main": [[lk("Crear pestañas y columna Cliente")], [lk("Escribir contenido")]]}
    return {"name": "Inspecciones · Instalar o reparar el panel de la hoja", "nodes": nodes, "connections": con,
            "settings": {"executionOrder": "v1"}}


if __name__ == '__main__':
    out, sheet_id = sys.argv[1], sys.argv[2]
    wf = instalador(sheet_id, {"googleSheetsOAuth2Api": {"id": "RELLENAR_CRED_SHEETS", "name": "Google Sheets · Ferronol"}})
    with open(out, 'w', encoding='utf8') as f:
        json.dump(wf, f, ensure_ascii=False, indent=2)
    print('instalador ok', out, len(wf['nodes']), 'nodos')
