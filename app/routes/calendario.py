from flask import render_template, jsonify
from flask_login import login_required, current_user
from app.models import Tarea, Configuracion
from app.routes import calendario_bp
from datetime import date

@calendario_bp.route('/')
@login_required
def index():
    return render_template('calendario/index.html', rol=current_user.rol)

@calendario_bp.route('/eventos')
@login_required
def eventos():
    tareas = Tarea.query.filter_by(activa=True).all()
    eventos = []

    for tarea in tareas:
        proxima = tarea.get_proxima_fecha()
        if not proxima:
            continue

        estado = tarea.get_estado_semaforo()
        color_map = {
            'vencida': '#EF4444',
            'hoy': '#F59E0B',
            'proxima': '#EAB308',
            'al_dia': '#10B981'
        }

        eventos.append({
            'id': tarea.id,
            'title': f"{tarea.elemento.nombre} — {tarea.descripcion[:40]}",
            'start': proxima.isoformat(),
            'color': color_map.get(estado, '#4A6572'),
            'url': f'/tareas/{tarea.id}',
            'extendedProps': {
                'estado': estado,
                'prioridad': tarea.prioridad,
                'descripcion': tarea.descripcion,
                'elemento': tarea.elemento.nombre,
                'frecuencia': tarea.get_frecuencia_texto()
            }
        })

    return jsonify(eventos)
