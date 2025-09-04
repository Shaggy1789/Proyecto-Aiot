from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
import cv2
import numpy as np
from mtcnn.mtcnn import MTCNN
import base64
import bluetooth

# Inicialización de la aplicación
app = Flask(__name__)


# Configuración de la base de datos (antes de cualquier ruta)
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': '',
    'database': 'seguridad_autos'
}
db = mysql.connector.connect(**db_config)
cursor = db.cursor(dictionary=True)

# Funciones auxiliares (antes de las rutas que las usan)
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

# Definición de todas las rutas
@app.route('/')
def home():
    print("Sesion actual:", dict(session))
    return render_template('index.html')

@app.route('/indexAdmin')
def indexAdmin():
    # Verificar sesión
    if 'usuario' not in session:
        flash('Debe iniciar sesión para acceder', 'error')
        return redirect(url_for('login_page'))

    try:
        # Obtener datos para el dashboard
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
            # Verificar si la imagen está en formato data URL
            if 'data:image' not in image_data:
                flash('Formato de imagen no válido', 'error')
                return redirect(url_for('register'))

            # Extraer la parte base64 de la cadena
            header, encoded = image_data.split(",", 1)

            # Decodificar la imagen base64
            binary_data = base64.b64decode(encoded)

            # Convertir a array numpy
            np_data = np.frombuffer(binary_data, dtype=np.uint8)

            # Decodificar la imagen con OpenCV
            frame = cv2.imdecode(np_data, cv2.IMREAD_COLOR)

            if frame is None:
                flash('Error al procesar la imagen facial', 'error')
                return redirect(url_for('register'))


            # Convertir de BGR a RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # Codificar la imagen para almacenamiento
            success, img_encoded = cv2.imencode('.jpg', frame_rgb)

            if not success:
                flash('Error al procesar la imagen facial', 'error')
                return redirect(url_for('register'))

            cursor.execute("SELECT usuario FROM usuarios WHERE usuario = %s", (usuario,))
            if cursor.fetchone():
                flash('El nombre de usuario ya está registrado', 'error')
                return redirect(url_for('register'))

            # Guardar en la base de datos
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
    # Si ya está autenticado, redirigir al panel
    if 'usuario' in session:
        return redirect(url_for('indexAdmin'))

    # Manejar POST (envío de formulario)
    if request.method == 'POST':
        try:
            data = request.get_json()
            usuario = data.get('usuario')
            contra = data.get('contra')

            # Validación básica
            if not usuario or not contra:
                return jsonify({'success': False, 'error': 'Campos requeridos faltantes'}), 400

            # Usa el cursor global ya definido
            cursor.execute("SELECT * FROM usuarios WHERE usuario = %s", (usuario,))
            user = cursor.fetchone()

            if not user or user['contra'] != contra:
                return jsonify({'success': False, 'error': 'Credenciales inválidas'}), 401

            # Establecer sesión
            session['usuario'] = usuario
            session.permanent = True  # Hacer persistente la sesión

            return jsonify({
                'success': True,
                'redirect': url_for('indexAdmin')  # URL para redirección
            })

        except Exception as e:
            print(f"Error en login: {str(e)}")
            return jsonify({'success': False, 'error': 'Error del servidor'}), 500

    # Mostrar formulario de login (GET)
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
            return redirect(url_for('index'))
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
            'id': user_data['id'],  # Nuevo: incluye el ID
            'username': user_data['usuario']  # Nombre de columna exacto
            # No incluimos 'contra' ni 'imagen_facial' por seguridad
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


@app.route('/control-rele/<estado>')
def control_rele(estado):
    # Verificar sesión primero
    if 'usuario' not in session:
        return jsonify({"status": "error", "message": "No autorizado"}), 401

    MAC_ESP32 = "F0:24:F9:45:97:66"  # Asegúrate que esta MAC es correcta
    sock = None

    try:
        sock = bluetooth.BluetoothSocket(bluetooth.RFCOMM)
        sock.settimeout(5.0)  # Timeout de 5 segundos
        sock.connect((MAC_ESP32, 1))

        # Comando según tu código ESP32
        cmd = '1' if estado == 'on' else '0'
        sock.send(cmd)

        # Esperar respuesta del ESP32 (opcional)
        try:
            response = sock.recv(1024).decode().strip()
        except:
            response = "Comando aceptado"

        return jsonify({
            "status": "success",
            "message": f"Relé {'encendido' if estado == 'on' else 'apagado'}",
            "response": response
        })

    except bluetooth.btcommon.BluetoothError as e:
        return jsonify({
            "status": "error",
            "message": f"Error Bluetooth: {str(e)}"
        }), 500
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error inesperado: {str(e)}"
        }), 500
    finally:
        if sock:
            try:
                sock.close()
            except:
                pass


@app.route('/verify-bt-connection', methods=['POST'])
def verify_bt_connection():
    if 'usuario' not in session:
        return jsonify({"connected": False, "message": "No autorizado"}), 401

    data = request.get_json()
    mac = data.get('mac', '')

    try:
        # Verificar si el dispositivo está disponible
        nearby_devices = bluetooth.discover_devices(duration=5, lookup_names=True)
        if not any(mac == addr for addr, _ in nearby_devices):
            return jsonify({
                "connected": False,
                "message": f"Dispositivo {mac} no encontrado"
            })

        # Intentar conexión real
        sock = bluetooth.BluetoothSocket(bluetooth.RFCOMM)
        sock.settimeout(5)
        try:
            sock.connect((mac, 1))
            sock.close()
            return jsonify({"connected": True})
        except Exception as e:
            return jsonify({
                "connected": False,
                "message": f"Error al conectar: {str(e)}"
            })

    except Exception as e:
        return jsonify({
            "connected": False,
            "message": f"Error Bluetooth: {str(e)}"
        }), 500

@app.route('/clear-flashes', methods=['POST'])
def clear_flashes():
    if '_flashes' in session:
        session.pop('_flashes')
    return jsonify({
        'success': True
    })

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
        # Procesar configuración del sistema
        parametro = request.form.get('parametro')
        valor = request.form.get('valor')

        try:
            # Ejemplo: Actualizar configuración en la base de datos
            cursor.execute("INSERT INTO configuraciones (parametro, valor) VALUES (%s, %s) "
                           "ON DUPLICATE KEY UPDATE valor = VALUES(valor)",
                           (parametro, valor))
            db.commit()
            flash('Configuración actualizada correctamente', 'success')
        except Exception as e:
            print(f"Error al guardar configuración: {str(e)}")
            flash('Error al guardar la configuración', 'danger')

    # Obtener configuraciones existentes
    try:
        cursor.execute("SELECT parametro, valor FROM configuraciones")
        configs = {item['parametro']: item['valor'] for item in cursor.fetchall()}
    except Exception as e:
        print(f"Error al leer configuraciones: {str(e)}")
        configs = {}

    return render_template('configuracion.html',
                           configs=configs,
                           opciones_roles=['Admin', 'Usuario', 'Invitado'])  # Ejemplo de datos adicionales

@app.route('/usuario/<int:id>')
def detalle_usuario(id):
    cursor.execute("SELECT * FROM usuarios_autorizados WHERE id = %s", (id,))
    usuario = cursor.fetchone()
    if usuario:
        return render_template('detalleUsuario.html', usuario=usuario)
    else:
        return "Usuario no encontrado", 404

# Añade estos endpoints a tu app.py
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


# Ruta para la página de edición
@app.route('/editarUsuario/<int:id>')
def editar_usuario_page(id):
    return render_template('editarUsuario.html', usuario_id=id)
# Endpoint para obtener usuarios (JSON)
@app.route('/api/usuarios', methods=['GET'])
def api_usuarios():
    try:
        cursor = db.cursor(dictionary=True)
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
    """Obtener un usuario específico por ID"""
    try:
        cursor.execute("""
            select * from usuarios_autorizados
            WHERE id = %s
        """, (id,))
        usuario = cursor.fetchone()

        if not usuario:
            return jsonify({
                'success': False,
                'error': 'Usuario no encontrado'
            }), 404

        return jsonify({
            'success': True,
            'data': usuario
        })
    except Exception as e:
        print(f"Error obteniendo usuario: {str(e)}")
        return jsonify({
            'success': False,
            'error': 'Error al obtener usuario'
        }), 500

# Endpoint para eliminar usuario
@app.route('/api/usuarios/<int:id>', methods=['DELETE'])
def eliminar_usuario(id):
    try:
        cursor = db.cursor()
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


# Bloque principal al final del archivo
if __name__ == '__main__':
    app.run()
