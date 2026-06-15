from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
import cv2
import numpy as np
from mtcnn.mtcnn import MTCNN
import base64
import requests
import json
from functools import wraps

# Inicialización de la aplicación
app = Flask(__name__)
app.secret_key = 'tu_clave_secreta_aqui'  # ¡IMPORTANTE! Cambia esto por una clave segura

# Configuración de la base de datos
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'seguridad_autos'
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
    detector = MTCNN()
    faces1 = detector.detect_faces(face1)
    faces2 = detector.detect_faces(face2)

    if not faces1 or not faces2:
        return False

    orb = cv2.ORB_create()
    kp1, des1 = orb.detectAndCompute(face1, None)
    kp2, des2 = orb.detectAndCompute(face2, None)

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(des1, des2)
    similar_regions = [i for i in matches if i.distance < 70]

    if len(matches) > 0:
        return len(similar_regions) / len(matches) > 0.9
    return False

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
    data = request.get_json()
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
        usuario = request.form['usuario']
        contra = request.form['contra']
        image_data = request.form['imageData']

        try:
            if 'data:image' not in image_data:
                flash('Formato de imagen no válido', 'error')
                return redirect(url_for('register'))

            header, encoded = image_data.split(",", 1)
            binary_data = base64.b64decode(encoded)
            np_data = np.frombuffer(binary_data, dtype=np.uint8)
            frame = cv2.imdecode(np_data, cv2.IMREAD_COLOR)

            if frame is None:
                flash('Error al procesar la imagen facial', 'error')
                return redirect(url_for('register'))

            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            success, img_encoded = cv2.imencode('.jpg', frame_rgb)

            if not success:
                flash('Error al procesar la imagen facial', 'error')
                return redirect(url_for('register'))

            cursor.execute("SELECT usuario FROM usuarios WHERE usuario = %s", (usuario,))
            if cursor.fetchone():
                flash('El nombre de usuario ya está registrado', 'error')
                return redirect(url_for('register'))

            cursor.execute(
                "INSERT INTO usuarios (usuario, contra, imagen_facial) VALUES (%s, %s, %s)",
                (usuario, contra, img_encoded.tobytes())
            )
            db.commit()

            session['usuario'] = usuario
            flash('Registro exitoso. Bienvenido a AutoSecure!', 'success')
            return redirect(url_for('indexAdmin'))

        except Exception as e:
            print(f"Error en el registro: {str(e)}")
            flash('Error en el sistema de seguridad. Intente nuevamente.', 'danger')
            return redirect(url_for('register'))

    return render_template('register.html')

@app.route('/login_page', methods=['GET', 'POST'])
def login_page():
    if 'usuario' in session:
        return redirect(url_for('indexAdmin'))

    if request.method == 'POST':
        try:
            data = request.get_json()
            usuario = data.get('usuario')
            contra = data.get('contra')

            if not usuario or not contra:
                return jsonify({'success': False, 'error': 'Campos requeridos faltantes'}), 400

            cursor.execute("SELECT * FROM usuarios WHERE usuario = %s", (usuario,))
            user = cursor.fetchone()

            if not user or user['contra'] != contra:
                return jsonify({'success': False, 'error': 'Credenciales inválidas'}), 401

            session['usuario'] = usuario
            session.permanent = True

            return jsonify({
                'success': True,
                'redirect': url_for('indexAdmin')
            })

        except Exception as e:
            print(f"Error en login: {str(e)}")
            return jsonify({'success': False, 'error': 'Error del servidor'}), 500

    return render_template('login.html')

@app.route('/registrar_usuario_autorizado', methods=['GET', 'POST'])
def registrar_usuario_autorizado():
    if request.method == 'POST':
        nombre = request.form['nombre']
        correo = request.form['correo']
        telefono = request.form['telefono']
        rol = request.form['rol']

        try:
            cursor.execute(
                "INSERT INTO usuarios_autorizados (nombre, correo, telefono, rol) VALUES (%s, %s, %s, %s)",
                (nombre, correo, telefono, rol)
            )
            db.commit()
            flash('Usuario autorizado registrado correctamente.', 'success')
            return redirect(url_for('indexAdmin'))
        except Exception as e:
            print(f"Error al registrar usuario autorizado: {str(e)}")
            flash('Error al registrar usuario autorizado.', 'danger')
            return redirect(url_for('registrar_usuario_autorizado'))

    return render_template('crearUsuario.html')

@app.route('/api/current-user', methods=['GET'])
def get_current_user():
    username = session.get('usuario')
    if not username:
        return jsonify({'success': False}), 200

    try:
        cursor.execute("""
            SELECT id, usuario 
            FROM usuarios 
            WHERE usuario = %s
        """, (username,))
        user_data = cursor.fetchone()

        if not user_data:
            return jsonify({
                'success': False,
                'error': 'Usuario no encontrado en DB'
            }), 404

        return jsonify({
            'success': True,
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
    try:
        cursor.execute("SELECT id, nombre, correo, telefono, rol FROM usuarios_autorizados")
        usuarios = cursor.fetchall()
        return render_template('Usuarios_autorizados.html',
                               usuarios=usuarios,
                               titulo="Listado Completo de Usuarios Autorizados")
    except Exception as e:
        print(f"Error al obtener usuarios: {str(e)}")
        flash('Error al cargar el listado de usuarios', 'danger')
        return redirect(url_for('indexAdmin'))

@app.route('/configuracion', methods=['GET', 'POST'])
def configuracion():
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
    cursor.execute("SELECT * FROM usuarios_autorizados WHERE id = %s", (id,))
    usuario = cursor.fetchone()
    if usuario:
        return render_template('detalleUsuario.html', usuario=usuario)
    else:
        return "Usuario no encontrado", 404

@app.route('/api/usuarios/<int:id>', methods=['PUT'])
def actualizar_usuario(id):
    try:
        data = request.get_json()
        cursor.execute("""
            UPDATE usuarios_autorizados 
            SET nombre = %s, correo = %s, telefono = %s, rol = %s
            WHERE id = %s
        """, (data['nombre'], data['correo'], data['telefono'], data['rol'], id))
        db.commit()
        return jsonify({'success': True, 'message': 'Usuario actualizado correctamente'})
    except Exception as e:
        print(f"Error actualizando usuario: {str(e)}")
        return jsonify({'error': 'Error al actualizar usuario'}), 500

@app.route('/editarUsuario/<int:id>')
def editar_usuario_page(id):
    return render_template('editarUsuario.html', usuario_id=id)

@app.route('/api/usuarios', methods=['GET'])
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
    app.run(host='0.0.0.0', port=5000, debug=True)