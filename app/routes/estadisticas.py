from flask import render_template, jsonify
from flask_login import login_required, current_user
from app.models import db, Tarea, Intervencion, Posposicion, Configuracion, Elemento
from app.routes import estadisticas_bp
from datetime import date
from dateutil.relativedelta import relativedelta

def _get_fechas_curso(curso):
    try:
        anio_inicio = int(curso.split('-')[0])
    except (ValueError, IndexError):
        anio_inicio = date.today().year
    return date(anio_inicio, 9, 1), date(anio_inicio + 1, 8, 31)

@estadisticas_bp.route('/')
@login_required
def index():
    curso = Configuracion.get('curso_escolar_activo', '2026-2027')
    inicio_curso, fin_curso = _get_fechas_curso(curso)
    hoy = date.today()
    hoy_efectivo = min(fin_curso, hoy)

    tareas_totales = Tarea.query.filter_by(activa=True).count()
    intervenciones_realizadas = db.session.query(
        db.func.count(db.distinct(Intervencion.tarea_id))
    ).filter(
        Intervencion.fecha_realizacion >= inicio_curso,
        Intervencion.fecha_realizacion <= hoy_efectivo
    ).scalar() or 0
    cumplimiento_general = round(intervenciones_realizadas / tareas_totales * 100, 1) if tareas_totales > 0 else 0

    # Cumplimiento por categoria
    cumplimiento_por_categoria = {}
    for categoria in Elemento.CATEGORIAS:
        tareas_cat = db.session.query(db.func.count(Tarea.id)).join(Elemento).filter(
            Elemento.categoria == categoria, Tarea.activa == True
        ).scalar() or 0
        interv_cat = db.session.query(db.func.count(db.distinct(Intervencion.tarea_id))).join(
            Tarea
        ).join(Elemento).filter(
            Elemento.categoria == categoria,
            Intervencion.fecha_realizacion >= inicio_curso,
            Intervencion.fecha_realizacion <= hoy_efectivo
        ).scalar() or 0
        cumplimiento_por_categoria[categoria] = round(interv_cat / tareas_cat * 100, 1) if tareas_cat > 0 else 0

    # Gasto mensual
    meses_es = ['Sep', 'Oct', 'Nov', 'Dic', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago']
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
        gasto_mensual_labels.append(meses_es[i])
        gasto_mensual_data.append(round(gasto / 100, 2))

    # Ranking mas pospuestas
    pospuestas_raw = db.session.query(
        Posposicion.tarea_id,
        db.func.count(Posposicion.id).label('cnt')
    ).filter(
        Posposicion.creado_en >= inicio_curso
    ).group_by(Posposicion.tarea_id).order_by(
        db.func.count(Posposicion.id).desc()
    ).limit(10).all()

    ranking_pospuestas = []
    for tarea_id, cnt in pospuestas_raw:
        t = db.session.get(Tarea, tarea_id)
        if t:
            ranking_pospuestas.append({'tarea': t.descripcion[:60], 'posposiciones': cnt})

    # Ranking mas costosas
    costosas_raw = db.session.query(
        Tarea,
        db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent).label('gasto')
    ).join(Intervencion).filter(
        Intervencion.fecha_realizacion >= inicio_curso,
        Intervencion.fecha_realizacion <= hoy_efectivo
    ).group_by(Tarea.id).order_by(
        db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent).desc()
    ).limit(10).all()

    ranking_costosas = [
        {'tarea': t.descripcion[:60], 'gasto': round((g or 0) / 100, 2)}
        for t, g in costosas_raw
    ]

    # Gasto por categoria
    gasto_por_categoria = {}
    for categoria in Elemento.CATEGORIAS:
        g = db.session.query(
            db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent)
        ).join(Tarea).join(Elemento).filter(
            Elemento.categoria == categoria,
            Intervencion.fecha_realizacion >= inicio_curso,
            Intervencion.fecha_realizacion <= hoy_efectivo
        ).scalar() or 0
        gasto_por_categoria[categoria] = round(g / 100, 2)

    return render_template('estadisticas/index.html',
                           curso=curso,
                           cumplimiento_general=cumplimiento_general,
                           tareas_totales=tareas_totales,
                           intervenciones_realizadas=intervenciones_realizadas,
                           cumplimiento_por_categoria=cumplimiento_por_categoria,
                           gasto_mensual_labels=gasto_mensual_labels,
                           gasto_mensual_data=gasto_mensual_data,
                           ranking_pospuestas=ranking_pospuestas,
                           ranking_costosas=ranking_costosas,
                           gasto_por_categoria=gasto_por_categoria,
                           rol=current_user.rol)
