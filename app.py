import base64
import os

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
import cv2
import numpy as np
import requests
from functools import wraps
from werkzeug.security import check_password_hash, generate_password_hash

# Inicialización de la aplicación
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'change-me-in-production')
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
)

# Configuración de la base de datos
db_config = {
    'host': os.getenv('MYSQL_HOST', 'localhost'),
    'user': os.getenv('MYSQL_USER', 'root'),
    'password': os.getenv('MYSQL_PASSWORD', ''),
    'database': os.getenv('MYSQL_DATABASE', 'iot_db')
}
db = mysql.connector.connect(**db_config)
cursor = db.cursor(dictionary=True)

# ===== CONFIGURACIÓN DEL ESP32 por WiFi =====
# ¡Cambia esta IP por la que muestra tu ESP32 en el monitor serie!
ESP32_CONFIG = {
    'ip': '192.168.137.198',  # IP que ves en Serial.println(WiFi.localIP())
    'port': 80,
    'timeout': 5  # segundos
}

def get_esp32_url(endpoint=''):
    """Construye la URL completa para el ESP32"""
    return f"http://{ESP32_CONFIG['ip']}:{ESP32_CONFIG['port']}{endpoint}"

def _json_payload():
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        return data
    return {}

def _decode_image_payload(image_data):
    if not image_data:
        return None

    try:
        if ',' in image_data:
            image_data = image_data.split(',', 1)[1]
        return base64.b64decode(image_data)
    except Exception:
        return None

def _image_to_gray(image_bytes):
    np_data = np.frombuffer(image_bytes, dtype=np.uint8)
    return cv2.imdecode(np_data, cv2.IMREAD_GRAYSCALE)

def _face_similarity(reference_bytes, probe_bytes):
    reference = _image_to_gray(reference_bytes)
    probe = _image_to_gray(probe_bytes)

    if reference is None or probe is None:
        return 0.0

    reference = cv2.resize(reference, (200, 200))
    probe = cv2.resize(probe, (200, 200))

    orb = cv2.ORB_create()
    _, des1 = orb.detectAndCompute(reference, None)
    _, des2 = orb.detectAndCompute(probe, None)

    if des1 is None or des2 is None:
        return 0.0

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)
    if not matches:
        return 0.0

    good_matches = [match for match in matches if match.distance < 70]
    return len(good_matches) / len(matches)

def _find_best_face_match(image_bytes):
    cursor.execute("""
        SELECT id, usuario, contra, imagen_facial
        FROM usuarios
        WHERE imagen_facial IS NOT NULL
    """)
    candidates = cursor.fetchall()

    best_user = None
    best_score = 0.0

    for candidate in candidates:
        score = _face_similarity(candidate['imagen_facial'], image_bytes)
        if score > best_score:
            best_score = score
            best_user = candidate

    return best_user, best_score

def login_required(f):
    """Decorador para proteger rutas que requieren autenticación"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario' not in session:
            return jsonify({"status": "error", "message": "No autorizado"}), 401
        return f(*args, **kwargs)
    return decorated_function

# Funciones auxiliares
def compare_faces(face1, face2):
    return _face_similarity(face1, face2) > 0.55

# ===== NUEVAS RUTAS PARA CONTROL WiFi =====

@app.route('/api/wifi-status', methods=['GET'])
@login_required
def wifi_status():
    """Verifica si el ESP32 está conectado y responde"""
    try:
        response = requests.get(get_esp32_url('/'), timeout=ESP32_CONFIG['timeout'])
        if response.status_code == 200:
            return jsonify({
                "connected": True,
                "ip": ESP32_CONFIG['ip'],
                "message": "ESP32 conectado correctamente"
            })
        else:
            return jsonify({
                "connected": False,
                "message": f"ESP32 respondió con código {response.status_code}"
            })
    except requests.exceptions.ConnectionError:
        return jsonify({
            "connected": False,
            "message": f"No se pudo conectar a {ESP32_CONFIG['ip']}. ¿El ESP32 está encendido?"
        })
    except requests.exceptions.Timeout:
        return jsonify({
            "connected": False,
            "message": "Tiempo de espera agotado. Verifica la conexión WiFi del ESP32"
        })
    except Exception as e:
        return jsonify({
            "connected": False,
            "message": f"Error: {str(e)}"
        })

@app.route('/api/control-rele', methods=['POST'])
@login_required
def api_control_rele():
    """Controla el relé vía WiFi (reemplaza /control-rele/<estado>)"""
    data = _json_payload()
    estado = data.get('estado')
    
    if estado not in ['on', 'off']:
        return jsonify({
            "status": "error",
            "message": "Estado inválido. Usa 'on' o 'off'"
        }), 400
    
    try:
        # Enviar comando al ESP32
        endpoint = '/on' if estado == 'on' else '/off'
        response = requests.get(get_esp32_url(endpoint), timeout=ESP32_CONFIG['timeout'])
        
        if response.status_code == 200 or response.status_code == 303:
            return jsonify({
                "status": "success",
                "message": f"Relé {'encendido' if estado == 'on' else 'apagado'} por WiFi",
                "esp32_response": response.status_code
            })
        else:
            return jsonify({
                "status": "error",
                "message": f"Error en ESP32: Código {response.status_code}"
            }), 500
            
    except requests.exceptions.ConnectionError:
        return jsonify({
            "status": "error",
            "message": "No se pudo conectar al ESP32. Verifica que esté encendido y en la misma red WiFi"
        }), 500
    except requests.exceptions.Timeout:
        return jsonify({
            "status": "error",
            "message": "El ESP32 no respondió a tiempo. Verifica su conexión"
        }), 500
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error inesperado: {str(e)}"
        }), 500

@app.route('/control-rele/estado', methods=['GET'])
@login_required
def get_rele_estado():
    """Obtiene el estado actual del relé desde el ESP32"""
    try:
        # El ESP32 devuelve HTML, buscamos el estado en el texto
        response = requests.get(get_esp32_url('/'), timeout=ESP32_CONFIG['timeout'])
        html = response.text
        
        # Determinar estado basado en el HTML
        if 'ENCENDIDO' in html:
            estado = 'on'
        elif 'APAGADO' in html:
            estado = 'off'
        else:
            estado = 'unknown'
            
        return jsonify({
            "status": "success",
            "estado": estado,
            "message": f"Relé está {estado}"
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"No se pudo obtener estado: {str(e)}"
        }), 500

# ===== RUTAS ORIGINALES (MODIFICADAS PARA REDIRIGIR) =====

@app.route('/')
def home():
    print("Sesion actual:", dict(session))
    return render_template('index.html')

@app.route('/indexAdmin')
def indexAdmin():
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))

    try:
        cursor.execute("SELECT COUNT(*) as total FROM usuarios_autorizados")
        stats = cursor.fetchone()
        return render_template('indexAdmin.html',
                           username=session['usuario'],
                           user_count=stats['total'])
    except Exception as e:
        print(f"Error en indexAdmin: {str(e)}")
        flash('Error al cargar el panel', 'error')
        return redirect(url_for('home'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        payload = _json_payload() if request.is_json else request.form.to_dict()
        usuario = (payload.get('usuario') or '').strip()
        contra = payload.get('contra') or ''
        image_data = payload.get('imageData') or ''
        wants_json = request.is_json

        if len(usuario) < 3:
            message = 'El usuario debe tener al menos 3 caracteres'
            if wants_json:
                return jsonify({'success': False, 'error': message}), 400
            flash(message, 'error')
            return redirect(url_for('register'))

        if len(contra) < 8:
            message = 'La contraseña debe tener al menos 8 caracteres'
            if wants_json:
                return jsonify({'success': False, 'error': message}), 400
            flash(message, 'error')
            return redirect(url_for('register'))

        try:
            if 'data:image' not in image_data:
                message = 'Formato de imagen no válido'
                if wants_json:
                    return jsonify({'success': False, 'error': message}), 400
                flash(message, 'error')
                return redirect(url_for('register'))

            header, encoded = image_data.split(",", 1)
            binary_data = base64.b64decode(encoded)
            np_data = np.frombuffer(binary_data, dtype=np.uint8)
            frame = cv2.imdecode(np_data, cv2.IMREAD_COLOR)

            if frame is None:
                message = 'Error al procesar la imagen facial'
                if wants_json:
                    return jsonify({'success': False, 'error': message}), 400
                flash(message, 'error')
                return redirect(url_for('register'))

            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            success, img_encoded = cv2.imencode('.jpg', frame_rgb)

            if not success:
                message = 'Error al procesar la imagen facial'
                if wants_json:
                    return jsonify({'success': False, 'error': message}), 400
                flash(message, 'error')
                return redirect(url_for('register'))

            cursor.execute("SELECT usuario FROM usuarios WHERE usuario = %s", (usuario,))
            existing_user = cursor.fetchone()
            hashed_password = generate_password_hash(contra)

            if existing_user:
                cursor.execute(
                    "UPDATE usuarios SET contra = %s, imagen_facial = %s WHERE usuario = %s",
                    (hashed_password, img_encoded.tobytes(), usuario)
                )
                message = 'Usuario actualizado correctamente.'
            else:
                cursor.execute(
                    "INSERT INTO usuarios (usuario, contra, imagen_facial) VALUES (%s, %s, %s)",
                    (usuario, hashed_password, img_encoded.tobytes())
                )
                message = 'Registro exitoso. Bienvenido a AutoSecure!'

            db.commit()

            session['usuario'] = usuario
            if wants_json:
                return jsonify({
                    'success': True,
                    'message': message,
                    'redirect': url_for('indexAdmin'),
                    'username': usuario
                })
            flash(message, 'success')
            return redirect(url_for('indexAdmin'))

        except Exception as e:
            print(f"Error en el registro: {str(e)}")
            message = 'Error en el sistema de seguridad. Intente nuevamente.'
            if wants_json:
                return jsonify({'success': False, 'error': message}), 500
            flash(message, 'danger')
            return redirect(url_for('register'))

    return render_template('register.html')

@app.route('/login_page', methods=['GET', 'POST'])
def login_page():
    if 'usuario' in session:
        return redirect(url_for('indexAdmin'))

    if request.method == 'POST':
        try:
            data = _json_payload() or request.form.to_dict()
            usuario = (data.get('usuario') or '').strip()
            contra = data.get('contra') or ''
            facial_login = bool(data.get('facial_login'))
            image_data = data.get('imageData')

            if facial_login or (image_data and not usuario and not contra):
                image_bytes = _decode_image_payload(image_data)
                if image_bytes is None:
                    return jsonify({'success': False, 'error': 'No se recibió una imagen válida'}), 400

                user, score = _find_best_face_match(image_bytes)
                if not user or score < 0.55:
                    return jsonify({'success': False, 'error': 'Rostro no reconocido'}), 401

                session['usuario'] = user['usuario']
                session.permanent = True
                return jsonify({
                    'success': True,
                    'redirect': url_for('indexAdmin'),
                    'username': user['usuario']
                })

            if not usuario or not contra:
                return jsonify({'success': False, 'error': 'Campos requeridos faltantes'}), 400

            cursor.execute("SELECT * FROM usuarios WHERE usuario = %s", (usuario,))
            user = cursor.fetchone()

            if not user:
                return jsonify({'success': False, 'error': 'Credenciales inválidas'}), 401

            stored_password = user['contra'] or ''
            password_ok = False
            if stored_password.startswith(('pbkdf2:', 'scrypt:', 'argon2:')):
                password_ok = check_password_hash(stored_password, contra)
            else:
                password_ok = stored_password == contra
                if password_ok:
                    cursor.execute(
                        "UPDATE usuarios SET contra = %s WHERE id = %s",
                        (generate_password_hash(contra), user['id'])
                    )
                    db.commit()

            if not password_ok:
                return jsonify({'success': False, 'error': 'Credenciales inválidas'}), 401

            session['usuario'] = usuario
            session.permanent = True

            return jsonify({
                'success': True,
                'redirect': url_for('indexAdmin'),
                'username': usuario
            })

        except Exception as e:
            print(f"Error en login: {str(e)}")
            return jsonify({'success': False, 'error': 'Error del servidor'}), 500

    return render_template('login.html')

@app.route('/registrar_usuario_autorizado', methods=['GET', 'POST'])
def registrar_usuario_autorizado():
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))

    if request.method == 'POST':
        nombre = request.form.get('nombre', '').strip()
        correo = request.form.get('correo', '').strip().lower()
        telefono = request.form.get('telefono', '').strip()
        rol = request.form.get('rol', '').strip()

        if not nombre or not correo or not telefono or not rol:
            flash('Todos los campos son obligatorios.', 'error')
            return redirect(url_for('registrar_usuario_autorizado'))

        try:
            cursor.execute("""
                SELECT id
                FROM usuarios_autorizados
                WHERE correo = %s OR telefono = %s OR nombre = %s
                LIMIT 1
            """, (correo, telefono, nombre))
            existing = cursor.fetchone()

            if existing:
                cursor.execute("""
                    UPDATE usuarios_autorizados
                    SET nombre = %s, correo = %s, telefono = %s, rol = %s
                    WHERE id = %s
                """, (nombre, correo, telefono, rol, existing['id']))
                flash('Usuario autorizado actualizado correctamente.', 'success')
            else:
                cursor.execute(
                    "INSERT INTO usuarios_autorizados (nombre, correo, telefono, rol) VALUES (%s, %s, %s, %s)",
                    (nombre, correo, telefono, rol)
                )
                flash('Usuario autorizado registrado correctamente.', 'success')
            db.commit()
            return redirect(url_for('indexAdmin'))
        except Exception as e:
            print(f"Error al registrar usuario autorizado: {str(e)}")
            flash('Error al registrar usuario autorizado.', 'danger')
            return redirect(url_for('registrar_usuario_autorizado'))

    return render_template('crearUsuario.html')

@app.route('/api/current-user', methods=['GET'])
@login_required
def get_current_user():
    username = session.get('usuario')

    try:
        cursor.execute("""
            SELECT id, usuario
            FROM usuarios 
            WHERE usuario = %s
        """, (username,))
        user_data = cursor.fetchone()

        if not user_data:
            return jsonify({
                'success': True,
                'authenticated': False,
                'id': None,
                'username': ''
            }), 200

        return jsonify({
            'success': True,
            'authenticated': True,
            'id': user_data['id'],
            'username': user_data['usuario']
        })

    except Exception as e:
        print(f"Error en /api/current-user: {str(e)}")
        return jsonify({
            'success': False,
            'error': 'Error de base de datos'
        }), 500

@app.route('/control-relee')
def relee():
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))
    return render_template('control_relee.html')

# RUTA ANTIGUA DE BLUETOOTH - Comentada pero conservada por si acaso
# @app.route('/control-rele/<estado>')
# def control_rele(estado):
#     # Esta ruta ha sido reemplazada por /api/control-rele (POST)
#     pass

@app.route('/clear-flashes', methods=['POST'])
def clear_flashes():
    if '_flashes' in session:
        session.pop('_flashes')
    return jsonify({'success': True})

@app.route('/usuarios_autorizados', methods=['GET'])
def usuarios_autorizados():
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))

    try:
        cursor.execute("SELECT id, nombre, correo, telefono, rol FROM usuarios_autorizados")
        usuarios = cursor.fetchall()
        return render_template('usuariosAutorizados.html',
                               usuarios=usuarios,
                               titulo="Listado Completo de Usuarios Autorizados")
    except Exception as e:
        print(f"Error al obtener usuarios: {str(e)}")
        flash('Error al cargar el listado de usuarios', 'danger')
        return redirect(url_for('indexAdmin'))

@app.route('/configuracion', methods=['GET', 'POST'])
def configuracion():
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))

    if request.method == 'POST':
        parametro = request.form.get('parametro')
        valor = request.form.get('valor')
        try:
            cursor.execute("INSERT INTO configuraciones (parametro, valor) VALUES (%s, %s) "
                           "ON DUPLICATE KEY UPDATE valor = VALUES(valor)",
                           (parametro, valor))
            db.commit()
            flash('Configuración actualizada correctamente', 'success')
        except Exception as e:
            print(f"Error al guardar configuración: {str(e)}")
            flash('Error al guardar la configuración', 'danger')

    try:
        cursor.execute("SELECT parametro, valor FROM configuraciones")
        configs = {item['parametro']: item['valor'] for item in cursor.fetchall()}
    except Exception as e:
        print(f"Error al leer configuraciones: {str(e)}")
        configs = {}

    return render_template('configuracion.html',
                           configs=configs,
                           opciones_roles=['Admin', 'Usuario', 'Invitado'])

@app.route('/usuario/<int:id>')
def detalle_usuario(id):
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))

    cursor.execute("SELECT * FROM usuarios_autorizados WHERE id = %s", (id,))
    usuario = cursor.fetchone()
    if usuario:
        return render_template('detalleUsuario.html', usuario=usuario)
    else:
        return "Usuario no encontrado", 404

@app.route('/api/usuarios/<int:id>', methods=['PUT'])
@login_required
def actualizar_usuario(id):
    try:
        data = _json_payload()

        if not data.get('nombre') or not data.get('correo') or not data.get('rol'):
            return jsonify({'success': False, 'error': 'Datos incompletos'}), 400

        cursor.execute("""
            SELECT id
            FROM usuarios_autorizados
            WHERE (correo = %s OR telefono = %s)
              AND id <> %s
            LIMIT 1
        """, (data['correo'].strip().lower(), (data.get('telefono') or '').strip(), id))
        duplicate = cursor.fetchone()
        if duplicate:
            return jsonify({'success': False, 'error': 'Ya existe otro usuario con ese correo o teléfono'}), 409

        cursor.execute("""
            UPDATE usuarios_autorizados 
            SET nombre = %s, correo = %s, telefono = %s, rol = %s
            WHERE id = %s
        """, (
            data['nombre'].strip(),
            data['correo'].strip().lower(),
            (data.get('telefono') or '').strip(),
            data['rol'].strip(),
            id
        ))
        db.commit()
        return jsonify({'success': True, 'message': 'Usuario actualizado correctamente'})
    except Exception as e:
        print(f"Error actualizando usuario: {str(e)}")
        return jsonify({'error': 'Error al actualizar usuario'}), 500

@app.route('/editarUsuario/<int:id>')
def editar_usuario_page(id):
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))
    return render_template('editarUsuario.html', usuario_id=id)

@app.route('/api/usuarios', methods=['GET'])
@login_required
def api_usuarios():
    try:
        cursor.execute("""
            SELECT id, nombre, correo, telefono, rol 
            FROM usuarios_autorizados
            ORDER BY nombre ASC
        """)
        usuarios = cursor.fetchall()
        return jsonify(usuarios)
    except Exception as e:
        print(f"Error en API usuarios: {str(e)}")
        return jsonify({'error': 'Error al obtener usuarios'}), 500

@app.route('/api/usuarios/<int:id>', methods=['GET'])
@login_required
def obtener_usuario(id):
    try:
        cursor.execute("""
            SELECT * FROM usuarios_autorizados
            WHERE id = %s
        """, (id,))
        usuario = cursor.fetchone()
        if not usuario:
            return jsonify({'success': False, 'error': 'Usuario no encontrado'}), 404
        return jsonify({'success': True, 'data': usuario})
    except Exception as e:
        print(f"Error obteniendo usuario: {str(e)}")
        return jsonify({'success': False, 'error': 'Error al obtener usuario'}), 500

@app.route('/api/usuarios/<int:id>', methods=['DELETE'])
@login_required
def eliminar_usuario(id):
    try:
        cursor.execute("DELETE FROM usuarios_autorizados WHERE id = %s", (id,))
        db.commit()
        return jsonify({'success': True})
    except Exception as e:
        print(f"Error eliminando usuario: {str(e)}")
        return jsonify({'error': 'Error al eliminar usuario'}), 500

@app.route('/logout')
def logout():
    session.pop('usuario', None)
    flash('Sesión cerrada', 'info')
    return redirect(url_for('home'))

if __name__ == '__main__':
    # Corre en todas las interfaces de red para que otros dispositivos puedan acceder
    app.run(
        host='0.0.0.0',
        port=int(os.getenv('PORT', '5000')),
        debug=os.getenv('FLASK_DEBUG', '0') == '1'
    )
