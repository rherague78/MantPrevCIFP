import os
from app import create_app, db

app = create_app(os.environ.get('FLASK_ENV', 'development'))

@app.shell_context_processor
def make_shell_context():
    from app.models import (Usuario, Elemento, Tarea, Intervencion,
                            Posposicion, Presupuesto, Auditoria, Configuracion)
    return {
        'db': db, 'Usuario': Usuario, 'Elemento': Elemento,
        'Tarea': Tarea, 'Intervencion': Intervencion
    }

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0', port=5000)
