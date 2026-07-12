from flask import render_template, send_file, request, jsonify
from flask_login import login_required, current_user
from app.models import db, Tarea, Intervencion, Auditoria, Configuracion, Elemento
from app.routes import informes_bp
from datetime import date
from dateutil.relativedelta import relativedelta
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from reportlab.lib.units import inch, cm
from reportlab.lib.enums import TA_CENTER, TA_LEFT

def _build_cabecera_pdf(styles, institucion, direccion, titulo):
    elementos = []
    titulo_style = ParagraphStyle('Titulo', parent=styles['Heading1'],
                                   fontSize=16, textColor=colors.HexColor('#4A6572'),
                                   alignment=TA_CENTER, spaceAfter=4)
    sub_style = ParagraphStyle('Sub', parent=styles['Normal'],
                                fontSize=10, alignment=TA_CENTER, spaceAfter=2)
    doc_style = ParagraphStyle('Doc', parent=styles['Normal'],
                                fontSize=13, textColor=colors.HexColor('#344955'),
                                alignment=TA_CENTER, spaceBefore=8, spaceAfter=4)
    elementos.append(Paragraph(f'<b>{institucion}</b>', titulo_style))
    elementos.append(Paragraph('Consejería de Educación del Gobierno de Canarias', sub_style))
    elementos.append(Paragraph(f'{direccion}', sub_style))
    elementos.append(HRFlowable(width='100%', thickness=2, color=colors.HexColor('#4A6572')))
    elementos.append(Paragraph(titulo, doc_style))
    elementos.append(Spacer(1, 0.3*cm))
    return elementos

def _build_pie_pdf(styles, director):
    pie_style = ParagraphStyle('Pie', parent=styles['Normal'], fontSize=9,
                                alignment=TA_LEFT, textColor=colors.grey)
    return [
        Spacer(1, 1*cm),
        HRFlowable(width='100%', thickness=1, color=colors.lightgrey),
        Spacer(1, 0.3*cm),
        Paragraph(f'Firma del Director: {director}', pie_style),
        Paragraph('_' * 40, pie_style),
        Spacer(1, 0.5*cm),
        Paragraph(f'Generado el {date.today().strftime("%d/%m/%Y")}', pie_style)
    ]

@informes_bp.route('/')
@login_required
def index():
    return render_template('informes/index.html', rol=current_user.rol, hoy=date.today())

@informes_bp.route('/orden-trabajo')
@login_required
def orden_trabajo():
    from datetime import timedelta
    hoy = date.today()
    dias = request.args.get('dias', 7, type=int)
    inicio = hoy
    fin = hoy + timedelta(days=dias)

    tareas_pendientes = []
    for tarea in Tarea.query.filter_by(activa=True).all():
        proxima = tarea.get_proxima_fecha()
        if proxima and inicio <= proxima <= fin:
            tareas_pendientes.append(tarea)

    tareas_pendientes.sort(key=lambda t: t.get_proxima_fecha())

    return render_template('informes/orden_trabajo.html',
                           tareas=tareas_pendientes,
                           hoy=hoy, fin=fin, dias=dias,
                           rol=current_user.rol)

@informes_bp.route('/orden-trabajo.pdf')
@login_required
def orden_trabajo_pdf():
    from datetime import timedelta
    hoy = date.today()
    dias = request.args.get('dias', 7, type=int)
    fin = hoy + timedelta(days=dias)

    tareas_pendientes = []
    for tarea in Tarea.query.filter_by(activa=True).all():
        proxima = tarea.get_proxima_fecha()
        if proxima and hoy <= proxima <= fin:
            tareas_pendientes.append((tarea, proxima))
    tareas_pendientes.sort(key=lambda x: x[1])

    institucion = Configuracion.get('institucion', 'CIFP Villa de Agüimes')
    direccion = Configuracion.get('direccion', 'C/Alcorac 50, 35118 Agüimes')
    director = Configuracion.get('director', 'Raúl Hernández Aguiar')

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                             rightMargin=2*cm, leftMargin=2*cm,
                             topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    elements = _build_cabecera_pdf(styles, institucion, direccion,
                                    f'Orden de Trabajo — {hoy.strftime("%d/%m/%Y")} al {fin.strftime("%d/%m/%Y")}')

    if tareas_pendientes:
        data = [['#', 'Elemento', 'Tarea', 'Fecha', 'Prioridad', 'Realizado']]
        for i, (tarea, proxima) in enumerate(tareas_pendientes, 1):
            data.append([
                str(i),
                tarea.elemento.nombre if tarea.elemento else '',
                tarea.descripcion[:60],
                proxima.strftime('%d/%m/%Y'),
                tarea.prioridad.upper(),
                ''
            ])

        col_widths = [1*cm, 4*cm, 8*cm, 2.5*cm, 2*cm, 2.5*cm]
        table = Table(data, colWidths=col_widths)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A6572')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f4f8')]),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(table)
    else:
        elements.append(Paragraph('No hay tareas pendientes en el período seleccionado.',
                                   styles['Normal']))

    elements.extend(_build_pie_pdf(styles, director))
    doc.build(elements)
    buffer.seek(0)

    return send_file(buffer, mimetype='application/pdf', as_attachment=True,
                     download_name=f'orden_trabajo_{hoy.isoformat()}.pdf')

@informes_bp.route('/mensual')
@login_required
def mensual():
    mes = request.args.get('mes', date.today().month, type=int)
    anio = request.args.get('anio', date.today().year, type=int)
    inicio = date(anio, mes, 1)
    fin = inicio + relativedelta(months=1) - relativedelta(days=1)

    intervenciones = Intervencion.query.filter(
        Intervencion.fecha_realizacion >= inicio,
        Intervencion.fecha_realizacion <= fin
    ).order_by(Intervencion.fecha_realizacion).all()

    gasto_total = sum(i.coste_total_cent for i in intervenciones)
    correctas = sum(1 for i in intervenciones if i.resultado == 'correcto')
    incidencias = sum(1 for i in intervenciones if i.resultado == 'con_incidencia')
    pendientes = sum(1 for i in intervenciones if i.resultado == 'pendiente_reparacion')

    return render_template('informes/mensual.html',
                           mes_nombre=inicio.strftime('%B de %Y'),
                           mes=mes, anio=anio,
                           inicio=inicio, fin=fin,
                           intervenciones=intervenciones,
                           gasto_total=round(gasto_total / 100, 2),
                           correctas=correctas,
                           incidencias=incidencias,
                           pendientes=pendientes,
                           rol=current_user.rol)

@informes_bp.route('/mensual.pdf')
@login_required
def mensual_pdf():
    mes = request.args.get('mes', date.today().month, type=int)
    anio = request.args.get('anio', date.today().year, type=int)
    inicio = date(anio, mes, 1)
    fin = inicio + relativedelta(months=1) - relativedelta(days=1)

    intervenciones = Intervencion.query.filter(
        Intervencion.fecha_realizacion >= inicio,
        Intervencion.fecha_realizacion <= fin
    ).order_by(Intervencion.fecha_realizacion).all()

    institucion = Configuracion.get('institucion', 'CIFP Villa de Agüimes')
    direccion = Configuracion.get('direccion', 'C/Alcorac 50, 35118 Agüimes')
    director = Configuracion.get('director', 'Raúl Hernández Aguiar')

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=2*cm, leftMargin=2*cm,
                             topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    elements = _build_cabecera_pdf(styles, institucion, direccion,
                                    f'Informe Mensual — {inicio.strftime("%B %Y").title()}')

    # Resumen
    gasto_total = sum(i.coste_total_cent for i in intervenciones)
    resumen_data = [
        ['Total intervenciones', str(len(intervenciones))],
        ['Correctas', str(sum(1 for i in intervenciones if i.resultado == 'correcto'))],
        ['Con incidencia', str(sum(1 for i in intervenciones if i.resultado == 'con_incidencia'))],
        ['Gasto total', f'{gasto_total/100:.2f} €'],
    ]
    t_resumen = Table(resumen_data, colWidths=[8*cm, 5*cm])
    t_resumen.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#e8eef5')),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_resumen)
    elements.append(Spacer(1, 0.5*cm))

    if intervenciones:
        data = [['Fecha', 'Elemento', 'Tarea', 'Resultado', 'Coste (€)']]
        for i in intervenciones:
            data.append([
                i.fecha_realizacion.strftime('%d/%m/%Y'),
                i.tarea.elemento.nombre[:20] if i.tarea and i.tarea.elemento else '',
                i.tarea.descripcion[:40] if i.tarea else '',
                {'correcto': 'Correcto', 'con_incidencia': 'Incidencia',
                 'pendiente_reparacion': 'Pendiente'}.get(i.resultado, i.resultado),
                f'{i.coste_total:.2f}'
            ])
        col_widths = [2.5*cm, 4*cm, 7*cm, 3*cm, 2.5*cm]
        table = Table(data, colWidths=col_widths)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4A6572')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f4f8')]),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ]))
        elements.append(table)

    elements.extend(_build_pie_pdf(styles, director))
    doc.build(elements)
    buffer.seek(0)

    return send_file(buffer, mimetype='application/pdf', as_attachment=True,
                     download_name=f'informe_mensual_{anio}_{mes:02d}.pdf')

@informes_bp.route('/auditoria')
@login_required
def auditoria():
    if current_user.rol != 'admin':
        return 'Acceso denegado', 403

    usuario_filter = request.args.get('usuario', '')
    accion_filter = request.args.get('accion', '')
    entidad_filter = request.args.get('entidad', '')
    pagina = request.args.get('pagina', 1, type=int)

    query = Auditoria.query
    if usuario_filter:
        query = query.filter(Auditoria.usuario_id == int(usuario_filter))
    if accion_filter:
        query = query.filter(Auditoria.accion == accion_filter)
    if entidad_filter:
        query = query.filter(Auditoria.entidad == entidad_filter)

    registros = query.order_by(Auditoria.timestamp.desc()).paginate(page=pagina, per_page=30, error_out=False)

    from app.models import Usuario
    usuarios = Usuario.query.all()

    return render_template('informes/auditoria.html',
                           registros=registros,
                           usuarios=usuarios,
                           usuario_filter=usuario_filter,
                           accion_filter=accion_filter,
                           entidad_filter=entidad_filter,
                           rol=current_user.rol)
