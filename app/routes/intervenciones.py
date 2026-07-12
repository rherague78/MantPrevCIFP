from flask import render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from app.models import db, Intervencion, Tarea, Adjunto, Auditoria
from app.routes import intervenciones_bp
from datetime import date
import os
import json
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'pdf', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@intervenciones_bp.route('/')
@login_required
def lista():
    pagina = request.args.get('pagina', 1, type=int)
    tarea_id = request.args.get('tarea_id', None, type=int)
    resultado_filter = request.args.get('resultado', '')
    fecha_desde = request.args.get('fecha_desde', '')
    fecha_hasta = request.args.get('fecha_hasta', '')

    query = Intervencion.query

    if tarea_id:
        query = query.filter_by(tarea_id=tarea_id)
    if resultado_filter:
        query = query.filter_by(resultado=resultado_filter)
    if fecha_desde:
        try:
            query = query.filter(Intervencion.fecha_realizacion >= date.fromisoformat(fecha_desde))
        except ValueError:
            pass
    if fecha_hasta:
        try:
            query = query.filter(Intervencion.fecha_realizacion <= date.fromisoformat(fecha_hasta))
        except ValueError:
            pass

    intervenciones = query.order_by(
        Intervencion.fecha_realizacion.desc()
    ).paginate(page=pagina, per_page=25, error_out=False)

    return render_template('intervenciones/lista.html',
                           intervenciones=intervenciones,
                           tarea_id=tarea_id,
                           resultado_filter=resultado_filter,
                           fecha_desde=fecha_desde,
                           fecha_hasta=fecha_hasta,
                           rol=current_user.rol)


@intervenciones_bp.route('/nueva/<int:tarea_id>', methods=['GET', 'POST'])
@login_required
def nueva(tarea_id):
    if not current_user.tiene_permiso('crear'):
        flash('No tienes permiso para registrar intervenciones', 'error')
        return redirect(url_for('tareas.lista'))

    tarea = Tarea.query.get_or_404(tarea_id)

    if request.method == 'POST':
        fecha_str = request.form.get('fecha_realizacion', str(date.today()))
        realizado_por = request.form.get('realizado_por', current_user.nombre)
        resultado = request.form.get('resultado', 'correcto')
        observaciones = request.form.get('observaciones', '')
        coste_mat = request.form.get('coste_materiales', '0').replace(',', '.')
        coste_mo = request.form.get('coste_mano_obra', '0').replace(',', '.')

        try:
            fecha_realizacion = date.fromisoformat(fecha_str)
            coste_mat_cent = int(float(coste_mat) * 100)
            coste_mo_cent = int(float(coste_mo) * 100)

            # Calcular próxima fecha basada en la fecha de realización
            proxima = tarea._calcular_siguiente_fecha(fecha_realizacion)

            # Permitir override manual de próxima fecha
            proxima_manual = request.form.get('proxima_fecha', '')
            if proxima_manual:
                try:
                    proxima = date.fromisoformat(proxima_manual)
                except ValueError:
                    pass

            intervencion = Intervencion(
                tarea_id=tarea_id,
                usuario_id=current_user.id,
                fecha_realizacion=fecha_realizacion,
                realizado_por=realizado_por,
                resultado=resultado,
                observaciones=observaciones,
                coste_materiales_cent=coste_mat_cent,
                coste_mano_obra_cent=coste_mo_cent,
                proxima_fecha=proxima
            )
            db.session.add(intervencion)
            db.session.flush()

            # Procesar adjuntos
            upload_folder = current_app.config['UPLOAD_FOLDER']
            if 'adjuntos' in request.files:
                for archivo in request.files.getlist('adjuntos'):
                    if archivo and archivo.filename and allowed_file(archivo.filename):
                        filename = secure_filename(archivo.filename)
                        # Evitar colisiones de nombre
                        import time
                        nombre_unico = f"{int(time.time())}_{filename}"
                        ruta_completa = os.path.join(upload_folder, nombre_unico)
                        archivo.save(ruta_completa)

                        adjunto = Adjunto(
                            intervencion_id=intervencion.id,
                            nombre_fichero=filename,
                            ruta=nombre_unico,
                            tipo_mime=archivo.content_type or 'application/octet-stream'
                        )
                        db.session.add(adjunto)

            # Auditoría
            reg = Auditoria(
                usuario_id=current_user.id,
                accion='crear',
                entidad='intervenciones',
                entidad_id=intervencion.id,
                datos_despues_json=json.dumps({
                    'tarea_id': tarea_id,
                    'fecha': str(fecha_realizacion),
                    'resultado': resultado,
                    'coste': (coste_mat_cent + coste_mo_cent) / 100
                })
            )
            db.session.add(reg)
            db.session.commit()

            flash('Intervención registrada correctamente', 'success')
            return redirect(url_for('tareas.detalle', id=tarea_id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al registrar: {str(e)}', 'error')

    proxima_estimada = tarea.get_proxima_fecha()
    return render_template('intervenciones/nueva.html',
                           tarea=tarea,
                           proxima_estimada=proxima_estimada,
                           hoy=date.today(),
                           rol=current_user.rol)


@intervenciones_bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@login_required
def editar(id):
    intervencion = Intervencion.query.get_or_404(id)

    if not current_user.tiene_permiso('editar'):
        flash('No tienes permiso para editar intervenciones', 'error')
        return redirect(url_for('intervenciones.lista'))

    if request.method == 'POST':
        datos_antes = {
            'resultado': intervencion.resultado,
            'observaciones': intervencion.observaciones
        }
        intervencion.resultado = request.form.get('resultado', intervencion.resultado)
        intervencion.observaciones = request.form.get('observaciones', '')
        intervencion.realizado_por = request.form.get('realizado_por', intervencion.realizado_por)

        coste_mat = request.form.get('coste_materiales', '0').replace(',', '.')
        coste_mo = request.form.get('coste_mano_obra', '0').replace(',', '.')
        try:
            intervencion.coste_materiales_cent = int(float(coste_mat) * 100)
            intervencion.coste_mano_obra_cent = int(float(coste_mo) * 100)
        except ValueError:
            pass

        reg = Auditoria(
            usuario_id=current_user.id,
            accion='editar',
            entidad='intervenciones',
            entidad_id=intervencion.id,
            datos_antes_json=json.dumps(datos_antes),
            datos_despues_json=json.dumps({'resultado': intervencion.resultado})
        )
        db.session.add(reg)

        try:
            db.session.commit()
            flash('Intervención actualizada correctamente', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error al actualizar: {str(e)}', 'error')

        return redirect(url_for('tareas.detalle', id=intervencion.tarea_id))

    return render_template('intervenciones/editar.html',
                           intervencion=intervencion,
                           rol=current_user.rol)


@intervenciones_bp.route('/<int:id>/borrar', methods=['POST'])
@login_required
def borrar(id):
    if not current_user.tiene_permiso('borrar'):
        flash('No tienes permiso para borrar intervenciones', 'error')
        return redirect(url_for('intervenciones.lista'))

    intervencion = Intervencion.query.get_or_404(id)
    tarea_id = intervencion.tarea_id

    reg = Auditoria(
        usuario_id=current_user.id,
        accion='borrar',
        entidad='intervenciones',
        entidad_id=intervencion.id,
        datos_antes_json=json.dumps({
            'tarea_id': tarea_id,
            'fecha': str(intervencion.fecha_realizacion),
            'resultado': intervencion.resultado
        })
    )
    db.session.add(reg)

    try:
        db.session.delete(intervencion)
        db.session.commit()
        flash('Intervención eliminada correctamente', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al eliminar: {str(e)}', 'error')

    return redirect(url_for('tareas.detalle', id=tarea_id))
