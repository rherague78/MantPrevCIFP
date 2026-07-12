from flask import render_template, request, redirect, url_for, flash, send_file
from flask_login import login_required, current_user
from app.models import db, Usuario, Configuracion, Auditoria
from app.routes import admin_bp
from datetime import datetime
from io import BytesIO
import json
import os
import shutil

def _admin_required():
    if current_user.rol != 'admin':
        flash('Acceso denegado. Solo administradores.', 'error')
        return False
    return True

@admin_bp.route('/')
@login_required
def index():
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    usuarios = Usuario.query.order_by(Usuario.nombre).all()
    config = {
        'dias_aviso': Configuracion.get('dias_antelacion_aviso', '15'),
        'curso_activo': Configuracion.get('curso_escolar_activo', '2026-2027'),
        'institucion': Configuracion.get('institucion', 'CIFP Villa de Agüimes'),
        'direccion': Configuracion.get('direccion', 'C/Alcorac 50, 35118 Agüimes'),
        'director': Configuracion.get('director', 'Raúl Hernández Aguiar'),
        'telefono': Configuracion.get('telefono', ''),
        'email_centro': Configuracion.get('email_centro', '')
    }
    total_registros_auditoria = Auditoria.query.count()

    return render_template('admin/index.html',
                           usuarios=usuarios,
                           config=config,
                           total_registros_auditoria=total_registros_auditoria,
                           rol=current_user.rol)

@admin_bp.route('/usuarios/nuevo', methods=['GET', 'POST'])
@login_required
def nuevo_usuario():
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        email = request.form.get('email', '').strip().lower()
        rol = request.form.get('rol', 'consulta')
        password = request.form.get('password', '')

        if not nombre or not email or not password:
            flash('Todos los campos son obligatorios', 'error')
            return render_template('admin/nuevo_usuario.html', rol=current_user.rol)

        if len(password) < 8:
            flash('La contraseña debe tener al menos 8 caracteres', 'error')
            return render_template('admin/nuevo_usuario.html', rol=current_user.rol)

        if Usuario.query.filter_by(email=email).first():
            flash('El email ya está registrado', 'error')
            return render_template('admin/nuevo_usuario.html', rol=current_user.rol)

        usuario = Usuario(nombre=nombre, email=email, rol=rol, activo=True)
        usuario.set_password(password)

        reg = Auditoria(
            usuario_id=current_user.id,
            accion='crear',
            entidad='usuarios',
            datos_despues_json=json.dumps({'nombre': nombre, 'email': email, 'rol': rol})
        )

        try:
            db.session.add(usuario)
            db.session.add(reg)
            db.session.commit()
            flash(f'Usuario {nombre} creado correctamente', 'success')
            return redirect(url_for('admin.index'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al crear usuario: {str(e)}', 'error')

    return render_template('admin/nuevo_usuario.html', rol=current_user.rol)

@admin_bp.route('/usuarios/<int:id>/editar', methods=['GET', 'POST'])
@login_required
def editar_usuario(id):
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    usuario = Usuario.query.get_or_404(id)

    if request.method == 'POST':
        datos_antes = {'nombre': usuario.nombre, 'rol': usuario.rol, 'activo': usuario.activo}
        usuario.nombre = request.form.get('nombre', usuario.nombre).strip()
        usuario.rol = request.form.get('rol', usuario.rol)
        usuario.activo = request.form.get('activo') == 'on'

        nueva_password = request.form.get('password', '').strip()
        if nueva_password:
            if len(nueva_password) < 8:
                flash('La contraseña debe tener al menos 8 caracteres', 'error')
                return render_template('admin/editar_usuario.html', usuario=usuario, rol=current_user.rol)
            usuario.set_password(nueva_password)

        reg = Auditoria(
            usuario_id=current_user.id,
            accion='editar',
            entidad='usuarios',
            entidad_id=usuario.id,
            datos_antes_json=json.dumps(datos_antes),
            datos_despues_json=json.dumps({'nombre': usuario.nombre, 'rol': usuario.rol})
        )

        try:
            db.session.add(reg)
            db.session.commit()
            flash(f'Usuario {usuario.nombre} actualizado correctamente', 'success')
            return redirect(url_for('admin.index'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error al actualizar: {str(e)}', 'error')

    return render_template('admin/editar_usuario.html', usuario=usuario, rol=current_user.rol)

@admin_bp.route('/usuarios/<int:id>/borrar', methods=['POST'])
@login_required
def borrar_usuario(id):
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    if id == current_user.id:
        flash('No puedes eliminar tu propia cuenta', 'error')
        return redirect(url_for('admin.index'))

    usuario = Usuario.query.get_or_404(id)
    reg = Auditoria(
        usuario_id=current_user.id,
        accion='borrar',
        entidad='usuarios',
        entidad_id=id,
        datos_antes_json=json.dumps({'nombre': usuario.nombre, 'email': usuario.email})
    )

    try:
        db.session.add(reg)
        db.session.delete(usuario)
        db.session.commit()
        flash(f'Usuario eliminado correctamente', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al eliminar: {str(e)}', 'error')

    return redirect(url_for('admin.index'))

@admin_bp.route('/configuracion', methods=['GET', 'POST'])
@login_required
def configuracion():
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        campos = ['dias_antelacion_aviso', 'curso_escolar_activo', 'institucion',
                  'direccion', 'director', 'telefono', 'email_centro']
        for campo in campos:
            valor = request.form.get(campo, '').strip()
            if valor:
                Configuracion.set(campo, valor)

        flash('Configuración guardada correctamente', 'success')
        return redirect(url_for('admin.index'))

    config = {
        'dias_antelacion_aviso': Configuracion.get('dias_antelacion_aviso', '15'),
        'curso_escolar_activo': Configuracion.get('curso_escolar_activo', '2026-2027'),
        'institucion': Configuracion.get('institucion', 'CIFP Villa de Agüimes'),
        'direccion': Configuracion.get('direccion', 'C/Alcorac 50, 35118 Agüimes'),
        'director': Configuracion.get('director', 'Raúl Hernández Aguiar'),
        'telefono': Configuracion.get('telefono', ''),
        'email_centro': Configuracion.get('email_centro', '')
    }
    return render_template('admin/configuracion.html', config=config, rol=current_user.rol)

@admin_bp.route('/backup')
@login_required
def backup():
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    db_path = os.path.join('instance', 'mantenprev.db')
    if not os.path.exists(db_path):
        # Buscar en ubicaciones alternativas
        for ruta in ['mantenprev.db', os.path.join('app', 'mantenprev.db')]:
            if os.path.exists(ruta):
                db_path = ruta
                break

    if os.path.exists(db_path):
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        try:
            with open(db_path, 'rb') as f:
                data = f.read()
            buffer = BytesIO(data)
            buffer.seek(0)

            reg = Auditoria(
                usuario_id=current_user.id,
                accion='export',
                entidad='sistema',
                datos_despues_json=json.dumps({'tipo': 'backup', 'timestamp': timestamp})
            )
            db.session.add(reg)
            db.session.commit()

            return send_file(buffer, mimetype='application/octet-stream',
                             as_attachment=True,
                             download_name=f'mantenprev_backup_{timestamp}.db')
        except Exception as e:
            flash(f'Error al crear backup: {str(e)}', 'error')
    else:
        flash('No se encontró la base de datos para hacer backup', 'error')

    return redirect(url_for('admin.index'))

@admin_bp.route('/exportar-json')
@login_required
def exportar_json():
    if not _admin_required():
        return redirect(url_for('dashboard.index'))

    from app.models import Tarea, Intervencion, Elemento

    datos = {
        'exportado_en': datetime.now().isoformat(),
        'elementos': [{'id': e.id, 'nombre': e.nombre, 'categoria': e.categoria} for e in Elemento.query.all()],
        'tareas': [{
            'id': t.id, 'elemento_id': t.elemento_id, 'descripcion': t.descripcion,
            'frecuencia_tipo': t.frecuencia_tipo, 'frecuencia_valor': t.frecuencia_valor,
            'coste_estimado': t.coste_estimado_cent / 100, 'prioridad': t.prioridad
        } for t in Tarea.query.all()],
        'intervenciones': [{
            'id': i.id, 'tarea_id': i.tarea_id, 'fecha': i.fecha_realizacion.isoformat(),
            'resultado': i.resultado, 'coste': i.coste_total
        } for i in Intervencion.query.all()]
    }

    buffer = BytesIO(json.dumps(datos, indent=2, ensure_ascii=False).encode('utf-8'))
    buffer.seek(0)

    return send_file(buffer, mimetype='application/json', as_attachment=True,
                     download_name=f'mantenprev_export_{datetime.now().strftime("%Y%m%d")}.json')
