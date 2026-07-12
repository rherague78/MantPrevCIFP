from flask import render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, Tarea, Elemento, Intervencion, Posposicion, Auditoria
from app.routes import tareas_bp
from datetime import date
import json

@tareas_bp.route('/')
@login_required
def lista():
    pagina = request.args.get('pagina', 1, type=int)
    categoria = request.args.get('categoria', '')
    prioridad = request.args.get('prioridad', '')
    frecuencia = request.args.get('frecuencia', '')
    estado = request.args.get('estado', '')
    busqueda = request.args.get('busqueda', '')

    query = Tarea.query.join(Elemento).filter(Tarea.activa == True)

    if categoria:
        query = query.filter(Elemento.categoria == categoria)
    if prioridad:
        query = query.filter(Tarea.prioridad == prioridad)
    if frecuencia:
        query = query.filter(Tarea.frecuencia_tipo == frecuencia)
    if busqueda:
        query = query.filter(
            db.or_(
                Tarea.descripcion.ilike(f'%{busqueda}%'),
                Elemento.nombre.ilike(f'%{busqueda}%')
            )
        )

    todas_tareas = query.all()

    if estado:
        todas_tareas = [t for t in todas_tareas if t.get_estado_semaforo() == estado]

    # Paginación manual
    per_page = 25
    total = len(todas_tareas)
    inicio = (pagina - 1) * per_page
    tareas_pagina = todas_tareas[inicio:inicio + per_page]

    total_paginas = (total + per_page - 1) // per_page

    hoy = date.today()

    return render_template('tareas/lista.html',
                           tareas=tareas_pagina,
                           pagina=pagina,
                           total_paginas=total_paginas,
                           total=total,
                           categoria=categoria,
                           prioridad=prioridad,
                           frecuencia=frecuencia,
                           estado=estado,
                           busqueda=busqueda,
                           categorias=Elemento.CATEGORIAS,
                           hoy=hoy,
                           rol=current_user.rol)


@tareas_bp.route('/nueva', methods=['GET', 'POST'])
@login_required
def nueva():
    if not current_user.tiene_permiso('admin') and current_user.rol != 'admin':
        flash('No tienes permiso para crear tareas', 'error')
        return redirect(url_for('tareas.lista'))

    elementos = Elemento.query.filter_by(activo=True).order_by(Elemento.nombre).all()

    if request.method == 'POST':
        elemento_id = request.form.get('elemento_id', type=int)
        descripcion = request.form.get('descripcion', '').strip()
        frecuencia_tipo = request.form.get('frecuencia_tipo', 'meses')
        frecuencia_valor = request.form.get('frecuencia_valor', 1, type=int)
        fecha_str = request.form.get('fecha_primera_revision', '')
        coste = request.form.get('coste_estimado', '0')
        prioridad = request.form.get('prioridad', 'media')
        normativa = request.form.get('normativa_ref', '')

        if not descripcion or not elemento_id:
            flash('Descripción y elemento son obligatorios', 'error')
            return render_template('tareas/nueva.html', elementos=elementos, rol=current_user.rol)

        try:
            fecha_rev = date.fromisoformat(fecha_str) if fecha_str else date(2026, 9, 10)
            coste_cent = int(float(coste.replace(',', '.')) * 100) if coste else 0

            tarea = Tarea(
                elemento_id=elemento_id,
                descripcion=descripcion,
                frecuencia_tipo=frecuencia_tipo,
                frecuencia_valor=frecuencia_valor,
                fecha_primera_revision=fecha_rev,
                coste_estimado_cent=coste_cent,
                prioridad=prioridad,
                normativa_ref=normativa,
                activa=True
            )
            db.session.add(tarea)
            db.session.flush()

            reg = Auditoria(
                usuario_id=current_user.id,
                accion='crear',
                entidad='tareas',
                entidad_id=tarea.id,
                datos_despues_json=json.dumps({'descripcion': descripcion, 'elemento_id': elemento_id})
            )
            db.session.add(reg)
            db.session.commit()

            flash('Tarea creada correctamente', 'success')
            return redirect(url_for('tareas.detalle', id=tarea.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al crear tarea: {str(e)}', 'error')

    return render_template('tareas/nueva.html', elementos=elementos, rol=current_user.rol)


@tareas_bp.route('/<int:id>')
@login_required
def detalle(id):
    tarea = Tarea.query.get_or_404(id)
    intervenciones = Intervencion.query.filter_by(tarea_id=id).order_by(
        Intervencion.fecha_realizacion.desc()
    ).all()
    posposiciones = Posposicion.query.filter_by(tarea_id=id).order_by(
        Posposicion.creado_en.desc()
    ).all()

    proxima_fecha = tarea.get_proxima_fecha()
    hoy = date.today()
    dias_pendientes = (proxima_fecha - hoy).days if proxima_fecha else None
    estado = tarea.get_estado_semaforo()

    return render_template('tareas/detalle.html',
                           tarea=tarea,
                           intervenciones=intervenciones,
                           posposiciones=posposiciones,
                           proxima_fecha=proxima_fecha,
                           dias_pendientes=dias_pendientes,
                           estado=estado,
                           hoy=hoy,
                           rol=current_user.rol)


@tareas_bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@login_required
def editar(id):
    if current_user.rol != 'admin':
        flash('Solo los administradores pueden editar tareas', 'error')
        return redirect(url_for('tareas.detalle', id=id))

    tarea = Tarea.query.get_or_404(id)
    elementos = Elemento.query.filter_by(activo=True).order_by(Elemento.nombre).all()

    if request.method == 'POST':
        datos_antes = {
            'descripcion': tarea.descripcion,
            'prioridad': tarea.prioridad,
            'frecuencia_tipo': tarea.frecuencia_tipo,
            'frecuencia_valor': tarea.frecuencia_valor,
        }

        tarea.descripcion = request.form.get('descripcion', tarea.descripcion).strip()
        tarea.prioridad = request.form.get('prioridad', tarea.prioridad)
        tarea.frecuencia_tipo = request.form.get('frecuencia_tipo', tarea.frecuencia_tipo)
        tarea.frecuencia_valor = request.form.get('frecuencia_valor', tarea.frecuencia_valor, type=int)
        tarea.normativa_ref = request.form.get('normativa_ref', '')
        coste = request.form.get('coste_estimado', '0')
        tarea.coste_estimado_cent = int(float(coste.replace(',', '.')) * 100) if coste else 0

        try:
            reg = Auditoria(
                usuario_id=current_user.id,
                accion='editar',
                entidad='tareas',
                entidad_id=tarea.id,
                datos_antes_json=json.dumps(datos_antes),
                datos_despues_json=json.dumps({'descripcion': tarea.descripcion, 'prioridad': tarea.prioridad})
            )
            db.session.add(reg)
            db.session.commit()
            flash('Tarea actualizada correctamente', 'success')
            return redirect(url_for('tareas.detalle', id=id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al actualizar: {str(e)}', 'error')

    return render_template('tareas/editar.html', tarea=tarea, elementos=elementos, rol=current_user.rol)


@tareas_bp.route('/<int:id>/baja', methods=['POST'])
@login_required
def baja(id):
    if current_user.rol != 'admin':
        flash('Solo los administradores pueden dar de baja tareas', 'error')
        return redirect(url_for('tareas.detalle', id=id))

    tarea = Tarea.query.get_or_404(id)
    tarea.activa = False

    reg = Auditoria(
        usuario_id=current_user.id,
        accion='borrar',
        entidad='tareas',
        entidad_id=tarea.id,
        datos_antes_json=json.dumps({'descripcion': tarea.descripcion, 'activa': True})
    )
    db.session.add(reg)
    db.session.commit()

    flash('Tarea dada de baja correctamente', 'success')
    return redirect(url_for('tareas.lista'))


@tareas_bp.route('/posponer/<int:id>', methods=['POST'])
@login_required
def posponer(id):
    if not current_user.tiene_permiso('editar'):
        flash('No tienes permiso para posponer tareas', 'error')
        return redirect(url_for('dashboard.index'))

    tarea = Tarea.query.get_or_404(id)
    fecha_nueva_str = request.form.get('fecha_nueva', '')
    motivo = request.form.get('motivo', '').strip()

    if not motivo:
        flash('El motivo es obligatorio para posponer una tarea', 'error')
        return redirect(request.referrer or url_for('tareas.detalle', id=id))

    if not fecha_nueva_str:
        flash('La nueva fecha es obligatoria', 'error')
        return redirect(request.referrer or url_for('tareas.detalle', id=id))

    try:
        fecha_nueva = date.fromisoformat(fecha_nueva_str)
        proxima_actual = tarea.get_proxima_fecha()

        if fecha_nueva <= date.today():
            flash('La nueva fecha debe ser futura', 'error')
            return redirect(request.referrer or url_for('tareas.detalle', id=id))

        posposicion = Posposicion(
            tarea_id=id,
            usuario_id=current_user.id,
            fecha_original=proxima_actual or date.today(),
            fecha_nueva=fecha_nueva,
            motivo=motivo
        )
        db.session.add(posposicion)

        reg = Auditoria(
            usuario_id=current_user.id,
            accion='posponer',
            entidad='tareas',
            entidad_id=id,
            datos_antes_json=json.dumps({'fecha_original': str(proxima_actual)}),
            datos_despues_json=json.dumps({'fecha_nueva': str(fecha_nueva), 'motivo': motivo})
        )
        db.session.add(reg)
        db.session.commit()

        flash('Tarea pospuesta correctamente', 'success')
    except ValueError:
        flash('Fecha no válida', 'error')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al posponer: {str(e)}', 'error')

    return redirect(request.referrer or url_for('tareas.detalle', id=id))


@tareas_bp.route('/registrar-lote', methods=['POST'])
@login_required
def registrar_lote():
    if not current_user.tiene_permiso('crear'):
        flash('No tienes permiso', 'error')
        return redirect(url_for('tareas.lista'))

    tareas_ids = request.form.getlist('tareas_ids')
    hoy = date.today()
    realizadas = 0

    for tarea_id_str in tareas_ids:
        try:
            tarea_id = int(tarea_id_str)
            tarea = Tarea.query.get(tarea_id)
            if tarea:
                proxima = tarea._calcular_siguiente_fecha(hoy)
                intervencion = Intervencion(
                    tarea_id=tarea_id,
                    usuario_id=current_user.id,
                    fecha_realizacion=hoy,
                    resultado='correcto',
                    realizado_por=current_user.nombre,
                    proxima_fecha=proxima
                )
                db.session.add(intervencion)
                realizadas += 1
        except Exception:
            continue

    try:
        db.session.commit()
        flash(f'{realizadas} tarea(s) registrada(s) correctamente', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {str(e)}', 'error')

    return redirect(url_for('tareas.lista'))
