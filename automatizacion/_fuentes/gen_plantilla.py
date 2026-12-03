"""Genera la plantilla del registro de inspecciones (.xlsx, para importar en Google Sheets)."""
import sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
from gen_panel import add_panel
from esquema import PRODUCCION, SEGURIDAD, MENSAJES, PERSONAL_COLS, LISTAS, PERSONAL_INICIAL, MATRIZ_RIESGO

OUT = sys.argv[1]
ROJO = 'A20000'
thin = Side(style='thin', color='BFBFBF')
B = Border(left=thin, right=thin, top=thin, bottom=thin)
BLOQUE_COLOR = {'Identificación': 'A20000', 'Clasificación': 'C0504D', 'Riesgo': 'E26B0A', 'Contenido': '7F7F7F',
                'Fotografías': '4F6228', 'Seguimiento': '1F497D', 'Revisión': '7030A0', 'Control': '595959'}
LARGAS = ('Texto_Original', 'Resumen', 'Accion_Correctora', 'Medida_Inmediata', 'Medida_Preventiva',
          'Comentarios', 'Nota_Revision')


def hfont():
    return Font(bold=True, color='FFFFFF', name='Calibri', size=10)


wb = Workbook()
wi = wb.active
wi.title = 'Instrucciones'


def hoja_registro(nombre, tabla, ejemplo):
    ws = wb.create_sheet(nombre)
    for c, (h, w, bloque, _lista) in enumerate(tabla, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = hfont(); cell.fill = PatternFill('solid', fgColor=BLOQUE_COLOR[bloque]); cell.border = B
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = 'B2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(tabla))}1'
    for c, (h, w, bloque, lista) in enumerate(tabla, 1):
        if not lista:
            continue
        col = get_column_letter(c)
        idx = list(LISTAS).index(lista) + 1
        ref = f"Listas!${get_column_letter(idx)}$2:${get_column_letter(idx)}${len(LISTAS[lista]) + 1}"
        dv = DataValidation(type='list', formula1=ref, allow_blank=True, errorStyle='warning', showErrorMessage=True,
                            errorTitle='Valor fuera de lista', error='El valor no está en la lista. Se acepta, pero revísalo.')
        ws.add_data_validation(dv); dv.add(f'{col}2:{col}5000')
    for c, (h, *_r) in enumerate(tabla, 1):
        cell = ws.cell(row=2, column=c, value=ejemplo.get(h, ''))
        cell.font = Font(italic=True, color='808080', size=10); cell.border = B
        cell.alignment = Alignment(vertical='top', wrap_text=h in LARGAS)


hoja_registro('Producción', PRODUCCION, {
    'ID_Reporte': 'PRO-0001', 'Fecha': '2026-11-19', 'Hora': '09:42', 'Semana': 'S47', 'Mes': '2026-11',
    'Reportado_Por': 'Nombre Apellido', 'Telefono': '34600000000',
    'Categoria_Informe': '6. Falta de útiles y herramientas', 'Zona': 'Talleres', 'Tarea': 'Revisión de equipos',
    'Texto_Original': 'Taller, hidrolimpiadora averiada, no se puede usar, esto es el antes',
    'Origen_Texto': 'Escrito', 'Resumen': 'Hidrolimpiadora averiada en el taller; queda fuera de uso hasta su reparación.',
    'Deficiencia': 'Sí', 'Prioridad': 'Media', 'Desviacion_Planificacion': 'No', 'Motivo_Desviacion': '',
    'Fase_Fotos': 'Antes', 'Num_Fotos': 2, 'Carpeta_Drive': 'https://drive.google.com/drive/folders/…',
    'Enlaces_Fotos': 'https://drive.google.com/file/d/… | https://drive.google.com/file/d/…', 'Estado': 'Abierto',
    'Accion_Correctora': 'Reparar o sustituir el equipo', 'Responsable': 'Ferronol',
    'Confianza_IA': 'Alta', 'Revisar': 'No', 'IDs_Mensajes': '3EB0A1…,3EB0A2…', 'Registrado_En': '2026-11-19 09:46'})

hoja_registro('Seguridad', SEGURIDAD, {
    'ID_Reporte': 'SEG-0001', 'Fecha': '2026-11-19', 'Hora': '10:15', 'Semana': 'S47', 'Mes': '2026-11',
    'Reportado_Por': 'Nombre Apellido', 'Telefono': '34600000000', 'Zona': 'Cargaderos',
    'Tipo_Hallazgo': 'Condición insegura', 'Riesgo': 'Caída al mismo nivel', 'EPI_Implicado': '',
    'Probabilidad': 'Alta', 'Consecuencias': 'Dañino', 'Nivel_Riesgo': 'Importante', 'Trabajo_Paralizado': 'No',
    'Empresa_Implicada': 'No consta', 'Texto_Original': 'Zona de cargaderos, suelo mojado y sin señalizar',
    'Origen_Texto': 'Escrito', 'Resumen': 'Suelo mojado sin señalización en la zona de cargaderos: riesgo de resbalón.',
    'Medida_Inmediata': 'Señalizar la zona', 'Medida_Preventiva': 'Secar el suelo y revisar el origen del agua',
    'Responsable': '', 'Plazo': 'Inmediato', 'Fase_Fotos': 'Única', 'Num_Fotos': 1, 'Estado': 'Abierto',
    'Alerta_Enviada': 'Sí', 'Confianza_IA': 'Alta', 'Revisar': 'No', 'Registrado_En': '2026-11-19 10:18'})

wm = wb.create_sheet('Mensajes')
for c, (h, w) in enumerate(MENSAJES, 1):
    cell = wm.cell(row=1, column=c, value=h); cell.font = hfont(); cell.fill = PatternFill('solid', fgColor='595959'); cell.border = B
    wm.column_dimensions[get_column_letter(c)].width = w
wm.freeze_panes = 'A2'

wp = wb.create_sheet('Personal')
for c, (h, w) in enumerate(PERSONAL_COLS, 1):
    cell = wp.cell(row=1, column=c, value=h); cell.font = hfont(); cell.fill = PatternFill('solid', fgColor=ROJO); cell.border = B
    wp.column_dimensions[get_column_letter(c)].width = w
for r, (n, p) in enumerate(PERSONAL_INICIAL, 2):
    wp.cell(row=r, column=1, value='').number_format = '@'
    wp.cell(row=r, column=2, value=n); wp.cell(row=r, column=3, value=p)
wp.freeze_panes = 'A2'

wl = wb.create_sheet('Listas')
for c, (h, vals) in enumerate(LISTAS.items(), 1):
    cell = wl.cell(row=1, column=c, value=h); cell.font = hfont(); cell.fill = PatternFill('solid', fgColor=ROJO); cell.border = B
    wl.column_dimensions[get_column_letter(c)].width = max(14, min(40, max(len(v) for v in vals) + 2))
    for r, v in enumerate(vals, 2):
        wl.cell(row=r, column=c, value=v).border = B
base = len(LISTAS) + 2
wl.cell(row=1, column=base, value='Matriz de riesgo (INSHT)').font = Font(bold=True, color=ROJO)
cons = LISTAS['Consecuencias']
color = {'Trivial': 'C6EFCE', 'Tolerable': 'E2EFDA', 'Moderado': 'FFEB9C', 'Importante': 'F8CBAD', 'Intolerable': 'FF7C80'}
wl.cell(row=2, column=base, value='Probabilidad \\ Consecuencias').font = Font(bold=True, size=9)
for j, cn in enumerate(cons):
    wl.cell(row=2, column=base + 1 + j, value=cn).font = Font(bold=True, size=9)
for i, p in enumerate(LISTAS['Probabilidad']):
    wl.cell(row=3 + i, column=base, value=p).font = Font(bold=True, size=9)
    for j, cn in enumerate(cons):
        v = MATRIZ_RIESGO[p][cn]
        cc = wl.cell(row=3 + i, column=base + 1 + j, value=v); cc.fill = PatternFill('solid', fgColor=color[v]); cc.border = B
for j in range(4):
    wl.column_dimensions[get_column_letter(base + j)].width = 22

wi.column_dimensions['A'].width = 3
wi.column_dimensions['B'].width = 115
L = [
    ('t', 'REGISTRO DE INSPECCIONES · FERRONOL – BIO OILS'),
    ('', ''),
    ('h', 'Dos grupos de WhatsApp, un solo registro'),
    ('p', '• Grupo «Inspecciones PRODUCCIÓN» → hoja Producción (IDs PRO-0001…).'),
    ('p', '• Grupo «Inspecciones SEGURIDAD» → hoja Seguridad (IDs SEG-0001…).'),
    ('p', 'El grupo decide el tipo de reporte. Si algo parece estar en el grupo equivocado, se marca «Revisar = Sí» con una nota.'),
    ('', ''),
    ('h', 'Cómo se reporta'),
    ('p', '1. Envía la foto (o varias fotos, o un vídeo) al grupo que corresponda.'),
    ('p', '2. Escribe un texto que diga QUÉ ves, DÓNDE y si es ANTES o DESPUÉS. Puede ir en la misma foto o en un mensaje justo después.'),
    ('p', '   Ej. producción: «Taller, hidrolimpiadora averiada, no se puede usar, esto es el antes».'),
    ('p', '   Ej. seguridad: «Zona de cargaderos, suelo mojado y sin señalizar».'),
    ('p', '3. Si son varias fotos del mismo asunto, envíalas seguidas (menos de 3 minutos entre una y otra). Basta un texto.'),
    ('p', '4. Las notas de voz todavía no se procesan: el sistema te pedirá que lo escribas.'),
    ('p', '5. El sistema responde en el grupo con el número del reporte en 2-5 minutos.'),
    ('p', '6. Para el DESPUÉS: RESPONDE (mantén pulsado → Responder) al mensaje de confirmación del reporte original y envía la foto.'),
    ('p', '   El reporte nuevo queda vinculado al original y el original pasa a «Cerrado».'),
    ('p', '7. Para corregir o añadir algo sin foto: RESPONDE a la confirmación con el texto. Se añade a «Comentarios» y se marca para revisar.'),
    ('p', '8. Mensajes sueltos sin foto ni respuesta a un reporte (saludos, «ok»…) se ignoran.'),
    ('', ''),
    ('h', 'Qué hace la automatización'),
    ('p', '• Analiza el texto y las fotos con IA (Claude) y rellena la fila.'),
    ('p', '• Guarda fotos y vídeos en Drive: Inspecciones / Producción|Seguridad / AAAA-MM / «fecha · ID · zona» / archivos renombrados.'),
    ('p', '• Seguridad: calcula el nivel de riesgo con la matriz del INSHT (hoja Listas). Si es Importante o Intolerable, envía un aviso inmediato por WhatsApp a prevención.'),
    ('p', '• Producción: usa los mismos 10 puntos del informe mensual de calidad y producción (columna Categoria_Informe).'),
    ('', ''),
    ('h', 'Criterio de Estado (el del informe mensual)'),
    ('p', 'Abierto: deficiencia en seguimiento.  ·  Pendiente: se arrastra de meses anteriores (se marca al cerrar el mes).  ·  Cerrado: resuelta o sin deficiencia.'),
    ('', ''),
    ('h', 'Hojas'),
    ('p', 'Producción / Seguridad — un reporte por fila.  ·  Mensajes — registro técnico, no editar.'),
    ('p', 'Personal — teléfono → nombre (rellenar la columna Teléfono con prefijo, p. ej. 34600000000).  ·  Listas — desplegables y matriz de riesgo.'),
    ('', ''),
    ('h', 'Importante'),
    ('p', 'No cambies el nombre de las hojas ni de las cabeceras (fila 1): la automatización escribe por nombre.'),
    ('p', 'La fila 2 de Producción y de Seguridad es un ejemplo: bórrala antes de empezar.'),
    ('p', 'Los reportes de seguridad pueden contener datos personales: limita quién tiene acceso a esta hoja y a la carpeta de Seguridad.'),
]
for r, (k, t) in enumerate(L, 2):
    cell = wi.cell(row=r, column=2, value=t)
    cell.alignment = Alignment(wrap_text=True, vertical='top')
    if k == 't':
        cell.font = Font(bold=True, size=14, color=ROJO)
    elif k == 'h':
        cell.font = Font(bold=True, size=11, color='FFFFFF'); cell.fill = PatternFill('solid', fgColor=ROJO)
    else:
        cell.font = Font(size=10)
wi.sheet_view.showGridLines = False
add_panel(wb)
wb.save(OUT)
print('plantilla ok', OUT)
