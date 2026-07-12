from flask import render_template, jsonify
from flask_login import login_required, current_user
from app.models import db, Tarea, Intervencion, Presupuesto, Configuracion
from app.routes import dashboard_bp
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

@dashboard_bp.route('/')
@login_required
def index():
    dias_aviso = int(Configuracion.get('dias_antelacion_aviso', '15'))
    hoy = date.today()
    curso = Configuracion.get('curso_escolar_activo', '2026-2027')

    tareas = Tarea.query.filter_by(activa=True).all()

    vencidas = []
    proximas_semana = []
    proximas_mes = []
    al_dia = []

    for tarea in tareas:
        proxima = tarea.get_proxima_fecha()
        if proxima:
            if proxima < hoy:
                vencidas.append(tarea)
            elif proxima <= hoy + timedelta(days=7):
                proximas_semana.append(tarea)
            elif proxima <= hoy + timedelta(days=dias_aviso):
                proximas_mes.append(tarea)
            else:
                al_dia.append(tarea)

    # Determinar inicio/fin del curso activo
    try:
        anio_inicio = int(curso.split('-')[0])
    except (ValueError, IndexError):
        anio_inicio = hoy.year
    inicio_curso = date(anio_inicio, 9, 1)
    fin_curso = date(anio_inicio + 1, 8, 31)

    presupuesto_actual = Presupuesto.query.filter_by(curso=curso).first()

    gasto_total = db.session.query(
        db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent)
    ).filter(
        Intervencion.fecha_realizacion >= inicio_curso,
        Intervencion.fecha_realizacion <= fin_curso
    ).scalar() or 0

    porcentaje_presupuesto = 0
    if presupuesto_actual and presupuesto_actual.importe_total_cent > 0:
        porcentaje_presupuesto = (gasto_total / presupuesto_actual.importe_total_cent) * 100

    # Gasto por mes del curso actual (12 meses)
    gasto_mensual_labels = []
    gasto_mensual_data = []
    for i in range(12):
        fecha = inicio_curso + relativedelta(months=i)
        gasto = db.session.query(
            db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent)
        ).filter(
            Intervencion.fecha_realizacion >= fecha,
            Intervencion.fecha_realizacion < fecha + relativedelta(months=1)
        ).scalar() or 0
        meses_es = ['Sep', 'Oct', 'Nov', 'Dic', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago']
        gasto_mensual_labels.append(meses_es[i])
        gasto_mensual_data.append(round(gasto / 100, 2))

    tareas_totales = len(tareas)
    intervenciones_realizadas = db.session.query(
        db.func.count(db.distinct(Intervencion.tarea_id))
    ).filter(
        Intervencion.fecha_realizacion >= inicio_curso,
        Intervencion.fecha_realizacion <= min(fin_curso, hoy)
    ).scalar() or 0
    cumplimiento = round((intervenciones_realizadas / tareas_totales * 100), 1) if tareas_totales > 0 else 0

    kpis = {
        'vencidas': len(vencidas),
        'proximas_7': len(proximas_semana),
        'proximas_aviso': len(proximas_mes),
        'al_dia': len(al_dia),
        'cumplimiento': cumplimiento,
        'gasto_actual': round(gasto_total / 100, 2),
        'presupuesto_total': round((presupuesto_actual.importe_total_cent / 100) if presupuesto_actual else 0, 2),
        'porcentaje_presupuesto': round(porcentaje_presupuesto, 1),
    }

    atencion_inmediata = sorted(
        vencidas + proximas_semana,
        key=lambda t: t.get_proxima_fecha() or date.today()
    )[:15]

    return render_template('dashboard/index.html',
                           kpis=kpis,
                           atencion_inmediata=atencion_inmediata,
                           gasto_mensual_labels=gasto_mensual_labels,
                           gasto_mensual_data=gasto_mensual_data,
                           hoy=hoy,
                           curso=curso,
                           rol=current_user.rol)
