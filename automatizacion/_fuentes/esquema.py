"""Fuente única de columnas, listas y textos: la usan la plantilla (gen_plantilla.py) y los flujos (gen_n8n.py)."""

LISTAS = {
    'Categoria_Informe': ['1. Inspección general', '2. Tiempos en permisos de trabajo', '3. Coordinación de actividades',
                          '4. Error de planificación y organización', '5. Mala utilización de productos',
                          '6. Falta de útiles y herramientas', '7. Falta de tiempo', '8. Falta de procedimientos',
                          '9. Formación e información', '10. Otros'],
    'Zona': ['Refino 1', 'Refino 2', 'Bio 1', 'Bio 2', 'Esterificación', 'Depuradora', 'Calles', 'Cubetos',
             'Decantadores', 'Lavadero de placas', 'Cargaderos', 'Redes enterradas / Fosos', 'Tanques', 'Talleres',
             'Sala de compresores', 'CCM', 'Oficinas', 'Otra'],
    'Prioridad': ['Alta', 'Media', 'Baja'],
    'Estado': ['Pendiente', 'Abierto', 'Cerrado'],
    'Fase_Fotos': ['Antes', 'Después', 'Antes y después', 'Única', 'Sin foto'],
    'Si_No': ['Sí', 'No'],
    'Motivo_Desviacion': ['Solicitud del cliente', 'Incidencia imprevista', 'Condicionante de planta', 'Falta de medios / útiles',
                          'Falta de personal', 'Permiso de trabajo', 'Otro'],
    'Responsable': ['Ferronol', 'Cliente', 'Otra contrata', 'Compartido'],
    'Tipo_Hallazgo': ['Acto inseguro', 'Condición insegura', 'Incidente / casi accidente', 'Buena práctica', 'Observación'],
    'Riesgo': ['Caída al mismo nivel', 'Caída a distinto nivel', 'Golpes / cortes', 'Atrapamiento', 'Contacto químico',
               'Proyección de partículas / fluidos', 'Incendio / explosión', 'Contacto eléctrico', 'Espacio confinado',
               'Trabajo en altura', 'Cargas suspendidas / izado', 'Atropello / carretillas', 'Ergonómico / sobreesfuerzo',
               'Temperaturas extremas', 'Orden y limpieza', 'Otro'],
    'Probabilidad': ['Baja', 'Media', 'Alta'],
    'Consecuencias': ['Ligeramente dañino', 'Dañino', 'Extremadamente dañino'],
    'Nivel_Riesgo': ['Trivial', 'Tolerable', 'Moderado', 'Importante', 'Intolerable'],
    'Paralizado': ['Sí', 'No', 'No consta'],
    'Empresa': ['Ferronol', 'Cliente', 'Otra contrata', 'No consta'],
    'Confianza': ['Alta', 'Media', 'Baja'],
    'Origen_Texto': ['Escrito', 'Sin texto'],
}

# Matriz de evaluación general de riesgos del INSHT: probabilidad x consecuencias -> nivel
MATRIZ_RIESGO = {
    'Baja': {'Ligeramente dañino': 'Trivial', 'Dañino': 'Tolerable', 'Extremadamente dañino': 'Moderado'},
    'Media': {'Ligeramente dañino': 'Tolerable', 'Dañino': 'Moderado', 'Extremadamente dañino': 'Importante'},
    'Alta': {'Ligeramente dañino': 'Moderado', 'Dañino': 'Importante', 'Extremadamente dañino': 'Intolerable'},
}
NIVELES_CON_ALERTA = ['Importante', 'Intolerable']

# (columna, ancho, bloque, lista-desplegable)
_ID = [('ID_Reporte', 11, 'Identificación', None), ('Fecha', 11, 'Identificación', None),
       ('Hora', 7, 'Identificación', None), ('Semana', 7, 'Identificación', None),
       ('Mes', 9, 'Identificación', None), ('Reportado_Por', 24, 'Identificación', None),
       ('Telefono', 14, 'Identificación', None), ('Cliente', 18, 'Identificación', None)]
_FOTOS = [('Fase_Fotos', 13, 'Fotografías', 'Fase_Fotos'), ('ID_Vinculado', 11, 'Fotografías', None),
          ('Num_Fotos', 8, 'Fotografías', None), ('Carpeta_Drive', 28, 'Fotografías', None),
          ('Enlaces_Fotos', 36, 'Fotografías', None)]
_REV = [('Confianza_IA', 10, 'Revisión', 'Confianza'), ('Revisar', 8, 'Revisión', 'Si_No'),
        ('Nota_Revision', 30, 'Revisión', None), ('Comentarios', 34, 'Revisión', None)]
_CTRL = [('IDs_Mensajes', 28, 'Control', None), ('ID_Msg_Confirmacion', 26, 'Control', None),
         ('Registrado_En', 17, 'Control', None)]

PRODUCCION = _ID + [
    ('Categoria_Informe', 30, 'Clasificación', None), ('Zona', 18, 'Clasificación', None),
    ('Tarea', 24, 'Clasificación', None),
    ('Texto_Original', 40, 'Contenido', None), ('Origen_Texto', 11, 'Contenido', 'Origen_Texto'),
    ('Resumen', 40, 'Contenido', None), ('Deficiencia', 10, 'Contenido', 'Si_No'),
    ('Prioridad', 9, 'Contenido', 'Prioridad'), ('Desviacion_Planificacion', 12, 'Contenido', 'Si_No'),
    ('Motivo_Desviacion', 22, 'Contenido', 'Motivo_Desviacion'),
] + _FOTOS + [
    ('Estado', 10, 'Seguimiento', 'Estado'), ('Accion_Correctora', 34, 'Seguimiento', None),
    ('Responsable', 14, 'Seguimiento', 'Responsable'), ('Fecha_Cierre', 11, 'Seguimiento', None),
] + _REV + _CTRL

SEGURIDAD = _ID + [
    ('Zona', 18, 'Clasificación', None), ('Tipo_Hallazgo', 20, 'Clasificación', 'Tipo_Hallazgo'),
    ('Riesgo', 24, 'Riesgo', 'Riesgo'), ('EPI_Implicado', 18, 'Riesgo', None),
    ('Probabilidad', 11, 'Riesgo', 'Probabilidad'), ('Consecuencias', 18, 'Riesgo', 'Consecuencias'),
    ('Nivel_Riesgo', 12, 'Riesgo', 'Nivel_Riesgo'), ('Trabajo_Paralizado', 11, 'Riesgo', 'Paralizado'),
    ('Empresa_Implicada', 14, 'Riesgo', 'Empresa'),
    ('Texto_Original', 40, 'Contenido', None), ('Origen_Texto', 11, 'Contenido', 'Origen_Texto'),
    ('Resumen', 40, 'Contenido', None),
    ('Medida_Inmediata', 30, 'Seguimiento', None), ('Medida_Preventiva', 30, 'Seguimiento', None),
    ('Responsable', 14, 'Seguimiento', 'Responsable'), ('Plazo', 11, 'Seguimiento', None),
] + _FOTOS + [
    ('Estado', 10, 'Seguimiento', 'Estado'), ('Fecha_Cierre', 11, 'Seguimiento', None),
    ('Alerta_Enviada', 9, 'Seguimiento', 'Si_No'),
] + _REV + _CTRL

MENSAJES = [('ID_Mensaje', 26), ('Grupo', 11), ('Fecha_Hora', 19), ('Timestamp', 12), ('Autor_Telefono', 16),
            ('Autor_Nombre', 20), ('Tipo', 10), ('Texto', 50), ('Cita_ID', 24), ('Drive_File_ID', 36), ('Mime', 16),
            ('Estado', 12), ('ID_Reporte', 11), ('Actualizado_En', 19)]

PERSONAL_COLS = [('Telefono', 16), ('Nombre', 32), ('Puesto', 26), ('Clientes', 30), ('Puede_Cerrar', 13)]
PERSONAL_INICIAL = []   # se rellena directamente en la hoja
# Clientes: cliente(s) donde trabaja siempre la persona (varios separados por comas). Uno solo = se asigna sin preguntar.
# Puede_Cerrar: casilla; además de quien reportó, estas personas pueden cerrar reportes de otros.

# Pestañas del catálogo (sustituyen a la antigua «Catálogo», que se sigue leyendo si estas no existen)
CLIENTES_COLS = [('Cliente', 24), ('Descripción', 70)]
ZONAS_COLS = [('Cliente', 24), ('Zona', 34)]
CATEGORIAS_COLS = [('Categoría', 40), ('Descripción', 70), ('Solo para el cliente', 24)]


# Catálogo inicial (pestaña «Catálogo» de la hoja). Clientes, zonas y categorías se amplían desde la hoja.
CATALOGO_INICIAL = {
    'clientes': [
        ('Bio Oils', 'Planta de Bio Oils (Huelva). En los mensajes puede aparecer como «Bio Oil», «Biooil» o «Vioil».'),
        ('Impala', 'Instalaciones de Impala (Huelva).'),
    ],
    'zonas': {'Bio Oils': ['Refino 1', 'Refino 2', 'Bio 1', 'Bio 2', 'Esterificación', 'Depuradora', 'Calles', 'Cubetos',
                           'Decantadores', 'Lavadero de placas', 'Cargaderos', 'Redes enterradas / Fosos', 'Tanques',
                           'Talleres', 'Sala de compresores', 'CCM', 'Oficinas']},
    # (cliente, categoría, descripción). Cliente vacío = categoría general, válida para cualquier cliente.
    'categorias': [
        ('', '1. Inspección general', 'Supervisión o constatación del estado de una zona o trabajo, sin otra incidencia concreta.'),
        ('', '2. Tiempos en permisos de trabajo', 'Esperas o retrasos relacionados con permisos de trabajo.'),
        ('', '3. Coordinación de actividades', 'Interferencias o medios compartidos con otras empresas o departamentos.'),
        ('', '4. Error de planificación y organización', 'Trabajos no planificados, cambios de planificación u organización deficiente.'),
        ('', '5. Mala utilización de productos', 'Uso incorrecto de productos o materiales.'),
        ('', '6. Falta de útiles y herramientas', 'Falta, avería o insuficiencia de medios, equipos o materiales.'),
        ('', '7. Falta de tiempo', 'El trabajo previsto no se ha podido completar en el tiempo disponible.'),
        ('', '8. Falta de procedimientos', 'No existe o no se sigue un procedimiento de trabajo.'),
        ('', '9. Formación e información', 'Carencias de formación o de información del personal.'),
        ('', '10. Otros', 'No encaja en ninguna de las anteriores.'),
    ],
}


def catalogo_js():
    """Catálogo inicial en el formato que usa el workflow (por defecto si la pestaña no existe o está vacía)."""
    return {'clientes': [{'nombre': n, 'desc': d} for n, d in CATALOGO_INICIAL['clientes']],
            'zonas': CATALOGO_INICIAL['zonas'],
            'categorias': [{'cliente': c, 'nombre': n, 'desc': d} for c, n, d in CATALOGO_INICIAL['categorias']]}


def cols(tabla):
    return [c[0] for c in tabla]
