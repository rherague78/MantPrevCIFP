import os
import json
from datetime import date
from app import create_app, db
from app.models import Tarea, Elemento

app = create_app('development')
with app.app_context():
    # Parse periodicidad to (frecuencia_tipo, frecuencia_valor)
    def parse_freq(freq_str):
        f = freq_str.lower()
        if 'mensual' in f: return 'meses', 1
        if 'trimestral' in f: return 'meses', 3
        if 'semestral' in f: return 'meses', 6
        if 'anual' in f: return 'anios', 1
        if 'cada' in f:
            parts = f.replace('cada', '').strip().split()
            if len(parts) >= 2:
                try:
                    val = int(parts[0])
                    tipo = parts[1]
                    if 'mes' in tipo: return 'meses', val
                    if 'año' in tipo or 'ao' in tipo or 'ano' in tipo: return 'anios', val
                    if 'sem' in tipo: return 'semanas', val
                    if 'd' in tipo: return 'dias', val
                except:
                    pass
        return 'meses', 1

    # Load JSON
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cat_path = os.path.join(base_dir, '..', 'catalogo-tareas.json')
    if os.path.exists(cat_path):
        with open(cat_path, 'r', encoding='utf-8') as f:
            tasks = json.load(f)
            
        print(f"Loading {len(tasks)} tasks...")
        
        # Insert them
        for t in tasks:
            elem_nombre = t.get('elem', 'General')
            desc = t.get('desc', 'Revisión')
            freq_str = t.get('freq', 'anual')
            
            tipo, val = parse_freq(freq_str)
            
            elem = Elemento.query.filter_by(nombre=elem_nombre).first()
            if not elem:
                elem = Elemento(nombre=elem_nombre, categoria='Otros', activo=True)
                db.session.add(elem)
                db.session.flush()
                
            tarea = Tarea(
                elemento_id=elem.id,
                descripcion=desc[:200],
                frecuencia_tipo=tipo,
                frecuencia_valor=val,
                fecha_primera_revision=date.today(),  # Counting from today
                activa=True,
                prioridad='media'
            )
            db.session.add(tarea)
            
        db.session.commit()
        print("Done!")
    else:
        print("catalogo-tareas.json not found!")
