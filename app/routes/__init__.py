from flask import Blueprint

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')
dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/')
tareas_bp = Blueprint('tareas', __name__, url_prefix='/tareas')
intervenciones_bp = Blueprint('intervenciones', __name__, url_prefix='/intervenciones')
economia_bp = Blueprint('economia', __name__, url_prefix='/economia')
estadisticas_bp = Blueprint('estadisticas', __name__, url_prefix='/estadisticas')
informes_bp = Blueprint('informes', __name__, url_prefix='/informes')
admin_bp = Blueprint('admin', __name__, url_prefix='/admin')
calendario_bp = Blueprint('calendario', __name__, url_prefix='/calendario')

from app.routes import auth, dashboard, tareas, intervenciones, economia, estadisticas, informes, admin, calendario
