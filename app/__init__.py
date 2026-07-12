from flask import Flask
from flask_login import LoginManager
from config import config_by_name
from app.models import db, Usuario
import os

login_manager = LoginManager()

def create_app(config_name='development'):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_by_name[config_name])

    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Por favor, inicia sesión para continuar.'
    login_manager.login_message_category = 'info'

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Usuario, int(user_id))

    with app.app_context():
        from app.routes import (auth_bp, dashboard_bp, tareas_bp, intervenciones_bp,
                                 economia_bp, estadisticas_bp, informes_bp, admin_bp, calendario_bp)

        app.register_blueprint(auth_bp)
        app.register_blueprint(dashboard_bp)
        app.register_blueprint(tareas_bp)
        app.register_blueprint(intervenciones_bp)
        app.register_blueprint(economia_bp)
        app.register_blueprint(estadisticas_bp)
        app.register_blueprint(informes_bp)
        app.register_blueprint(admin_bp)
        app.register_blueprint(calendario_bp)

        db.create_all()
        _initialize_app(app)

    return app


def _initialize_app(app):
    from app.models import Usuario, Configuracion, Elemento, Tarea
    import json
    from datetime import date

    try:
        if Usuario.query.count() == 0:
            admin = Usuario(
                nombre='Administrador',
                email='admin@cifp.es',
                rol='admin',
                activo=True,
                debe_cambiar_password=True
            )
            admin.set_password('cambiar123')
            db.session.add(admin)

            Configuracion.set('dias_antelacion_aviso', '15')
            Configuracion.set('curso_escolar_activo', '2026-2027')
            Configuracion.set('institucion', 'CIFP Villa de Agüimes')
            Configuracion.set('direccion', 'C/Alcorac 50, 35118 Agüimes')
            Configuracion.set('director', 'Raúl Hernández Aguiar')
            Configuracion.set('telefono', '928 780 456')
            Configuracion.set('email_centro', 'secretaria@cifpvilladaguimes.es')

            # Buscar catálogo en varias ubicaciones
            catalogo_path = None
            for ruta in [
                os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'catalogo-tareas.json'),
                os.path.join(os.getcwd(), 'catalogo-tareas.json'),
                'catalogo-tareas.json'
            ]:
                if os.path.exists(ruta):
                    catalogo_path = ruta
                    break

            if catalogo_path:
                with open(catalogo_path, 'r', encoding='utf-8') as f:
                    catalogo = json.load(f)
                    elementos_map = {}

                    for tarea_data in catalogo:
                        elem_nombre = tarea_data.get('elem', 'Otros')
                        if elem_nombre not in elementos_map:
                            categoria = _asignar_categoria(elem_nombre)
                            elemento = Elemento(
                                nombre=elem_nombre,
                                categoria=categoria,
                                activo=True
                            )
                            db.session.add(elemento)
                            db.session.flush()
                            elementos_map[elem_nombre] = elemento.id

                        freq_tipo, freq_valor = _parse_frecuencia(tarea_data.get('freq', 'Mensual'))
                        prioridad = _asignar_prioridad(freq_tipo, freq_valor)

                        tarea = Tarea(
                            elemento_id=elementos_map[elem_nombre],
                            descripcion=tarea_data.get('desc', ''),
                            frecuencia_tipo=freq_tipo,
                            frecuencia_valor=freq_valor,
                            fecha_primera_revision=date(2026, 9, 10),
                            coste_estimado_cent=0,
                            prioridad=prioridad,
                            normativa_ref=tarea_data.get('norm', ''),
                            activa=True
                        )
                        db.session.add(tarea)

            db.session.commit()
            print('✅ Base de datos inicializada: admin@cifp.es / cambiar123')
    except Exception as e:
        print(f'❌ Error al inicializar: {e}')
        db.session.rollback()


def _asignar_categoria(nombre):
    n = nombre.lower()
    if any(x in n for x in ['tejado', 'cubierta', 'techo', 'impermeabilización']):
        return 'Cubiertas'
    elif any(x in n for x in ['fachada', 'exterior', 'pintura exterior', 'jardín', 'patio']):
        return 'Exteriores'
    elif any(x in n for x in ['puerta', 'ventana', 'carpintería', 'persiana', 'cristal']):
        return 'Carpintería'
    elif any(x in n for x in ['calefacción', 'aire', 'ventilación', 'eléctrica', 'electricidad',
                                'agua', 'fontanería', 'gas', 'desagüe', 'ascensor', 'grupo']):
        return 'Instalaciones'
    elif any(x in n for x in ['pci', 'extintor', 'incendio', 'alarma', 'seguridad',
                                'emergencia', 'bies', 'detección', 'sprinkler']):
        return 'PCI'
    elif any(x in n for x in ['mesa', 'silla', 'pupitre', 'escritorio', 'mobiliario', 'armario']):
        return 'Mobiliario'
    elif any(x in n for x in ['estructura', 'escalera', 'suelo', 'piso', 'solera', 'forjado', 'muro']):
        return 'Estructura'
    return 'Otros'


def _asignar_prioridad(freq_tipo, freq_valor):
    if freq_tipo == 'semanas':
        return 'alta'
    elif freq_tipo == 'meses' and freq_valor <= 3:
        return 'alta'
    elif freq_tipo == 'meses':
        return 'media'
    elif freq_tipo == 'anios' and freq_valor <= 2:
        return 'media'
    return 'baja'


def _parse_frecuencia(text):
    mapping = {
        'semanal': ('semanas', 1),
        'cada 2 semanas': ('semanas', 2),
        'quincenal': ('semanas', 2),
        'mensual': ('meses', 1),
        'cada 2 meses': ('meses', 2),
        'bimestral': ('meses', 2),
        'trimestral': ('meses', 3),
        'semestral': ('meses', 6),
        'anual': ('anios', 1),
        'cada 2 años': ('anios', 2),
        'cada 3 años': ('anios', 3),
        'cada 4 años': ('anios', 4),
        'cada 5 años': ('anios', 5),
        'cada 8 años': ('anios', 8),
        'cada 10 años': ('anios', 10),
    }

    texto_lower = text.lower().strip()
    if texto_lower in mapping:
        return mapping[texto_lower]

    # Fallback: buscar patrón "Cada N años"
    import re
    m = re.match(r'cada\s+(\d+)\s+año', texto_lower)
    if m:
        return ('anios', int(m.group(1)))

    return ('meses', 1)
