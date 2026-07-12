from flask import render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, Usuario, Auditoria
from app.routes import auth_bp
from datetime import datetime
import json

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        remember = request.form.get('remember') == 'on'

        usuario = Usuario.query.filter_by(email=email, activo=True).first()

        if usuario and usuario.check_password(password):
            login_user(usuario, remember=remember)

            # Registrar auditoría de login
            reg = Auditoria(
                usuario_id=usuario.id,
                accion='login',
                entidad='usuarios',
                entidad_id=usuario.id,
                datos_despues_json=json.dumps({'email': email, 'timestamp': datetime.utcnow().isoformat()})
            )
            db.session.add(reg)
            db.session.commit()

            if usuario.debe_cambiar_password:
                flash('Por seguridad, debes cambiar tu contraseña.', 'info')
                return redirect(url_for('auth.cambiar_password'))

            next_page = request.args.get('next')
            flash(f'Bienvenido, {usuario.nombre}', 'success')
            return redirect(next_page or url_for('dashboard.index'))
        else:
            flash('Email o contraseña incorrectos.', 'error')

    return render_template('auth/login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    reg = Auditoria(
        usuario_id=current_user.id,
        accion='logout',
        entidad='usuarios',
        entidad_id=current_user.id
    )
    db.session.add(reg)
    db.session.commit()
    logout_user()
    flash('Sesión cerrada correctamente.', 'success')
    return redirect(url_for('auth.login'))


@auth_bp.route('/cambiar-password', methods=['GET', 'POST'])
@login_required
def cambiar_password():
    if request.method == 'POST':
        actual = request.form.get('password_actual', '')
        nueva = request.form.get('password_nueva', '')
        confirmar = request.form.get('password_confirmar', '')

        if not current_user.check_password(actual) and not current_user.debe_cambiar_password:
            flash('La contraseña actual no es correcta.', 'error')
            return redirect(url_for('auth.cambiar_password'))

        if len(nueva) < 8:
            flash('La nueva contraseña debe tener al menos 8 caracteres.', 'error')
            return redirect(url_for('auth.cambiar_password'))

        if nueva != confirmar:
            flash('Las contraseñas no coinciden.', 'error')
            return redirect(url_for('auth.cambiar_password'))

        current_user.set_password(nueva)
        current_user.debe_cambiar_password = False
        db.session.commit()

        flash('Contraseña cambiada correctamente.', 'success')
        return redirect(url_for('dashboard.index'))

    return render_template('auth/cambiar_password.html')
