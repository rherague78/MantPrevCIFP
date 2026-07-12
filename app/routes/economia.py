from flask import render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, Presupuesto, Intervencion, Configuracion, Elemento, Tarea, Auditoria
from app.routes import economia_bp
from datetime import date
from dateutil.relativedelta import relativedelta
import json

def _get_fechas_curso(curso):
    try:
        anio_inicio = int(curso.split('-')[0])
    except (ValueError, IndexError):
        anio_inicio = date.today().year
    return date(anio_inicio, 9, 1), date(anio_inicio + 1, 8, 31)

@economia_bp.route('/')
@login_required
def index():
    curso = Configuracion.get('curso_escolar_activo', '2026-2027')
    inicio_curso, fin_curso = _get_fechas_curso(curso)
    hoy = date.today()

    presupuesto = Presupuesto.query.filter_by(curso=curso).first()
    presupuesto_total_cent = presupuesto.importe_total_cent if presupuesto else 0

    gasto_total_cent = db.session.query(
        db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent)
    ).filter(
        Intervencion.fecha_realizacion >= inicio_curso,
        Intervencion.fecha_realizacion <= min(fin_curso, hoy)
    ).scalar() or 0

    porcentaje = round((gasto_total_cent / presupuesto_total_cent * 100), 1) if presupuesto_total_cent > 0 else 0

    # Proyeccion
    dias_totales = (fin_curso - inicio_curso).days
    dias_transcurridos = max((hoy - inicio_curso).days, 1)
    proyeccion_cent = int(gasto_total_cent * dias_totales / dias_transcurridos) if dias_transcurridos > 0 else 0

    estado_presupuesto = 'correcto'
    if porcentaje >= 100:
        estado_presupuesto = 'excedido'
    elif porcentaje >= 80:
        estado_presupuesto = 'alerta'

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

    # Gasto por categoria
    gasto_por_categoria = {}
    for categoria in Elemento.CATEGORIAS:
        gasto = db.session.query(
            db.func.sum(Intervencion.coste_materiales_cent + Intervencion.coste_mano_obra_cent)
        ).join(Tarea).join(Elemento).filter(
            Elemento.categoria == categoria,
            Intervencion.fecha_realizacion >= inicio_curso,
            Intervencion.fecha_realizacion <= min(fin_curso, hoy)
        ).scalar() or 0
        gasto_por_categoria[categoria] = round(gasto / 100, 2)

    # Ultimas intervenciones con coste
    intervenciones = Intervencion.query.filter(
        Intervencion.fecha_realizacion >= inicio_curso,
        Intervencion.fecha_realizacion <= min(fin_curso, hoy)
    ).order_by(Intervencion.fecha_realizacion.desc()).limit(20).all()

    return render_template('economia/index.html',
                           curso=curso,
                           presupuesto_total=round(presupuesto_total_cent / 100, 2),
                           gasto_total=round(gasto_total_cent / 100, 2),
                           porcentaje=porcentaje,
                           proyeccion=round(proyeccion_cent / 100, 2),
                           estado_presupuesto=estado_presupuesto,
                           gasto_mensual_labels=gasto_mensual_labels,
                           gasto_mensual_data=gasto_mensual_data,
                           gasto_por_categoria=gasto_por_categoria,
                           intervenciones=intervenciones,
                           tiene_presupuesto=presupuesto is not None,
                           rol=current_user.rol)

@economia_bp.route('/presupuesto', methods=['GET', 'POST'])
@login_required
def presupuesto():
    if current_user.rol != 'admin':
        flash('Solo administradores pueden gestionar presupuestos', 'error')
        return redirect(url_for('economia.index'))

    curso = Configuracion.get('curso_escolar_activo', '2026-2027')
    presupuesto_obj = Presupuesto.query.filter_by(curso=curso).first()

    if request.method == 'POST':
        importe_str = request.form.get('importe_total', '0').replace(',', '.')
        try:
            importe_cent = int(float(importe_str) * 100)
            desglose = {}
            for cat in Elemento.CATEGORIAS:
                val = request.form.get(f'cat_{cat}', '0').replace(',', '.')
                desglose[cat] = int(float(val) * 100) if val else 0

            if presupuesto_obj:
                datos_antes = {'importe': presupuesto_obj.importe_total_cent}
                presupuesto_obj.importe_total_cent = importe_cent
                presupuesto_obj.set_desglose(desglose)
            else:
                presupuesto_obj = Presupuesto(
                    curso=curso,
                    importe_total_cent=importe_cent
                )
                presupuesto_obj.set_desglose(desglose)
                db.session.add(presupuesto_obj)

            reg = Auditoria(
                usuario_id=current_user.id,
                accion='editar',
                entidad='presupuestos',
                entidad_id=1,
                datos_despues_json=json.dumps({'curso': curso, 'importe': importe_cent / 100})
            )
            db.session.add(reg)
            db.session.commit()
            flash('Presupuesto actualizado correctamente', 'success')
            return redirect(url_for('economia.index'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'error')

    desglose = presupuesto_obj.get_desglose() if presupuesto_obj else {}
    return render_template('economia/presupuesto.html',
                           curso=curso,
                           presupuesto=presupuesto_obj,
                           desglose=desglose,
                           categorias=Elemento.CATEGORIAS,
                           rol=current_user.rol)
