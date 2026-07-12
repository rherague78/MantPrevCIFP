from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
import json

db = SQLAlchemy()

class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuarios'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default='consulta')
    activo = db.Column(db.Boolean, default=True)
    debe_cambiar_password = db.Column(db.Boolean, default=False)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    intervenciones = db.relationship('Intervencion', backref='usuario', lazy=True)
    posposiciones = db.relationship('Posposicion', backref='usuario', lazy=True)
    registros_auditoria = db.relationship('Auditoria', backref='usuario', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def tiene_permiso(self, accion):
        permisos = {
            'admin': ['ver', 'crear', 'editar', 'borrar', 'admin'],
            'mantenimiento': ['ver', 'crear', 'editar'],
            'consulta': ['ver']
        }
        return accion in permisos.get(self.rol, [])


class Elemento(db.Model):
    __tablename__ = 'elementos'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(255), nullable=False)
    categoria = db.Column(db.String(50), nullable=False)
    ubicacion = db.Column(db.String(255))
    notas = db.Column(db.Text)
    activo = db.Column(db.Boolean, default=True)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    tareas = db.relationship('Tarea', backref='elemento', lazy=True, cascade='all, delete-orphan')

    CATEGORIAS = [
        'Estructura', 'Cubiertas', 'Carpintería', 'Instalaciones',
        'PCI', 'Exteriores', 'Mobiliario', 'Otros'
    ]


class Tarea(db.Model):
    __tablename__ = 'tareas'

    id = db.Column(db.Integer, primary_key=True)
    elemento_id = db.Column(db.Integer, db.ForeignKey('elementos.id'), nullable=False)
    descripcion = db.Column(db.Text, nullable=False)
    frecuencia_tipo = db.Column(db.String(20), nullable=False)  # dias|semanas|meses|anios
    frecuencia_valor = db.Column(db.Integer, nullable=False)
    fecha_primera_revision = db.Column(db.Date, nullable=False)
    coste_estimado_cent = db.Column(db.Integer, default=0)
    prioridad = db.Column(db.String(20), default='media')  # alta|media|baja
    normativa_ref = db.Column(db.String(255))
    activa = db.Column(db.Boolean, default=True)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    intervenciones = db.relationship('Intervencion', backref='tarea', lazy=True, cascade='all, delete-orphan')
    posposiciones = db.relationship('Posposicion', backref='tarea', lazy=True, cascade='all, delete-orphan')

    def get_proxima_fecha(self):
        """Calcula la próxima fecha de revisión."""
        from datetime import date as dt_date

        # Buscar la última intervención
        ultima_intervencion = Intervencion.query.filter_by(
            tarea_id=self.id
        ).order_by(Intervencion.fecha_realizacion.desc()).first()

        # Buscar la última posposición
        ultima_posposicion = Posposicion.query.filter_by(
            tarea_id=self.id
        ).order_by(Posposicion.creado_en.desc()).first()

        if ultima_intervencion and ultima_posposicion:
            # Si la posposición es posterior a la intervención, usar la posposición
            if ultima_posposicion.creado_en.date() > ultima_intervencion.fecha_realizacion:
                fecha_base = ultima_posposicion.fecha_nueva
            else:
                fecha_base = ultima_intervencion.fecha_realizacion
        elif ultima_intervencion:
            fecha_base = ultima_intervencion.fecha_realizacion
        elif ultima_posposicion:
            fecha_base = ultima_posposicion.fecha_nueva
        else:
            fecha_base = self.fecha_primera_revision

        return self._calcular_siguiente_fecha(fecha_base)

    def _calcular_siguiente_fecha(self, fecha_base):
        from datetime import timedelta
        from dateutil.relativedelta import relativedelta

        if self.frecuencia_tipo == 'dias':
            return fecha_base + timedelta(days=self.frecuencia_valor)
        elif self.frecuencia_tipo == 'semanas':
            return fecha_base + timedelta(weeks=self.frecuencia_valor)
        elif self.frecuencia_tipo == 'meses':
            return fecha_base + relativedelta(months=self.frecuencia_valor)
        elif self.frecuencia_tipo == 'anios':
            return fecha_base + relativedelta(years=self.frecuencia_valor)
        return fecha_base

    def get_estado_semaforo(self):
        """Devuelve el estado semáforo: vencida/hoy/proxima/al_dia"""
        proxima = self.get_proxima_fecha()
        if not proxima:
            return 'al_dia'
        hoy = date.today()
        if proxima < hoy:
            return 'vencida'
        elif proxima == hoy:
            return 'hoy'
        elif (proxima - hoy).days <= 15:
            return 'proxima'
        return 'al_dia'

    def get_frecuencia_texto(self):
        """Devuelve la frecuencia en texto legible."""
        mapping = {
            ('semanas', 1): 'Semanal',
            ('semanas', 2): 'Cada 2 semanas',
            ('meses', 1): 'Mensual',
            ('meses', 2): 'Cada 2 meses',
            ('meses', 3): 'Trimestral',
            ('meses', 6): 'Semestral',
            ('anios', 1): 'Anual',
            ('anios', 2): 'Cada 2 años',
            ('anios', 3): 'Cada 3 años',
            ('anios', 4): 'Cada 4 años',
            ('anios', 5): 'Cada 5 años',
            ('anios', 8): 'Cada 8 años',
            ('anios', 10): 'Cada 10 años',
        }
        return mapping.get((self.frecuencia_tipo, self.frecuencia_valor),
                           f'Cada {self.frecuencia_valor} {self.frecuencia_tipo}')


class Intervencion(db.Model):
    __tablename__ = 'intervenciones'

    id = db.Column(db.Integer, primary_key=True)
    tarea_id = db.Column(db.Integer, db.ForeignKey('tareas.id'), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    fecha_realizacion = db.Column(db.Date, nullable=False)
    realizado_por = db.Column(db.String(255))
    resultado = db.Column(db.String(50), nullable=False, default='correcto')
    observaciones = db.Column(db.Text)
    coste_materiales_cent = db.Column(db.Integer, default=0)
    coste_mano_obra_cent = db.Column(db.Integer, default=0)
    proxima_fecha = db.Column(db.Date)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    adjuntos = db.relationship('Adjunto', backref='intervencion', lazy=True, cascade='all, delete-orphan')

    @property
    def coste_total_cent(self):
        return (self.coste_materiales_cent or 0) + (self.coste_mano_obra_cent or 0)

    @property
    def coste_total(self):
        return self.coste_total_cent / 100


class Adjunto(db.Model):
    __tablename__ = 'adjuntos'

    id = db.Column(db.Integer, primary_key=True)
    intervencion_id = db.Column(db.Integer, db.ForeignKey('intervenciones.id'), nullable=False)
    nombre_fichero = db.Column(db.String(255), nullable=False)
    ruta = db.Column(db.String(500), nullable=False)
    tipo_mime = db.Column(db.String(50))
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)


class Posposicion(db.Model):
    __tablename__ = 'posposiciones'

    id = db.Column(db.Integer, primary_key=True)
    tarea_id = db.Column(db.Integer, db.ForeignKey('tareas.id'), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    fecha_original = db.Column(db.Date, nullable=False)
    fecha_nueva = db.Column(db.Date, nullable=False)
    motivo = db.Column(db.Text, nullable=False)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)


class Presupuesto(db.Model):
    __tablename__ = 'presupuestos'

    id = db.Column(db.Integer, primary_key=True)
    curso = db.Column(db.String(9), unique=True, nullable=False)
    importe_total_cent = db.Column(db.Integer, nullable=False, default=0)
    desglose_json = db.Column(db.Text, default='{}')
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    def get_desglose(self):
        try:
            return json.loads(self.desglose_json) if self.desglose_json else {}
        except Exception:
            return {}

    def set_desglose(self, desglose):
        self.desglose_json = json.dumps(desglose, ensure_ascii=False)


class Auditoria(db.Model):
    __tablename__ = 'auditoria'

    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    accion = db.Column(db.String(50), nullable=False)
    entidad = db.Column(db.String(50), nullable=False)
    entidad_id = db.Column(db.Integer)
    datos_antes_json = db.Column(db.Text)
    datos_despues_json = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def get_datos_antes(self):
        try:
            return json.loads(self.datos_antes_json) if self.datos_antes_json else {}
        except Exception:
            return {}

    def get_datos_despues(self):
        try:
            return json.loads(self.datos_despues_json) if self.datos_despues_json else {}
        except Exception:
            return {}


class Configuracion(db.Model):
    __tablename__ = 'configuracion'

    clave = db.Column(db.String(100), primary_key=True)
    valor = db.Column(db.Text, nullable=False)

    @classmethod
    def get(cls, clave, default=None):
        config = cls.query.filter_by(clave=clave).first()
        return config.valor if config else default

    @classmethod
    def set(cls, clave, valor):
        config = cls.query.filter_by(clave=clave).first()
        if config:
            config.valor = str(valor)
        else:
            config = cls(clave=clave, valor=str(valor))
            db.session.add(config)
        db.session.commit()
