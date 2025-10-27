from flask import Flask, render_template, jsonify, request, session
from datetime import timedelta
import pymysql
import os

app = Flask(__name__)
app.secret_key = "clave-secreta-temporal-12345"
app.permanent_session_lifetime = timedelta(days=7)

# --- Database Configuration ---
def get_db_connection():
    try:
        connection = pymysql.connect(
            host='localhost',      # O 'isladigital.xyz' si es remoto
            port=3306,            # O 3311 si es remoto
            user='valery',        # Usuario de MySQL
            password='valeryc',   # Contraseña de MySQL
            database='f58_valery',
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        print("✅ Conexión a BD exitosa")
        return connection
    except pymysql.MySQLError as e:
        print(f"❌ Error de MySQL: {e}")
        return None
    except Exception as e:
        print(f"❌ Error de conexión: {e}")
        return None

# --- Ruta básica de prueba ---
@app.route('/')
def home():
    return """
    <h1>¡La aplicación está funcionando! 🚀</h1>
    <p>Rutas disponibles:</p>
    <ul>
        <li><a href='/debug/db'>/debug/db</a> - Diagnóstico de base de datos</li>
        <li><a href='/index'>/index</a> - Página principal</li>
    </ul>
    """

# --- Ruta de diagnóstico ---
@app.route('/debug/db')
def debug_db():
    try:
        connection = get_db_connection()
        if connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 as test")
                result = cursor.fetchone()
                cursor.execute("SHOW TABLES")
                tables = cursor.fetchall()
            
            table_list = [list(table.values())[0] for table in tables]
            connection.close()
            
            return f"""
            <h1>✅ Conexión exitosa a la base de datos</h1>
            <p><strong>Test:</strong> {result}</p>
            <p><strong>Tablas encontradas ({len(tables)}):</strong></p>
            <ul>
                {''.join([f'<li>{table_name}</li>' for table_name in table_list])}
            </ul>
            <p><a href="/">Volver al inicio</a></p>
            """
        else:
            return """
            <h1>❌ No se pudo conectar a la base de datos</h1>
            <p>Verifica:</p>
            <ul>
                <li>Que MySQL esté ejecutándose</li>
                <li>Las credenciales de conexión</li>
                <li>Que la base de datos 'f58_valery' exista</li>
            </ul>
            <p><a href="/">Volver al inicio</a></p>
            """
    except Exception as e:
        return f"""
        <h1>❌ Error inesperado</h1>
        <p><strong>Error:</strong> {e}</p>
        <p><a href="/">Volver al inicio</a></p>
        """

# --- Página principal ---
@app.route("/index")
def index():
    connection = get_db_connection()
    productos = []
    
    if connection:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT id, nombre, descripcion, precio, imagen, categoria FROM producto")
                productos = cursor.fetchall()
                
                for producto in productos:
                    producto['precio'] = f"${float(producto['precio']):,.0f}"
                    
        except Exception as e:
            print(f"Error al cargar productos: {e}")
        finally:
            connection.close()
    
    return render_template("index.html", productos=productos)

# --- API de registro ---
@app.post("/api/register")
def api_register():
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    
    print(f"📝 Intento de registro: {name}, {email}")
    
    # Validaciones básicas
    if not name or not email or not password:
        return jsonify({"ok": False, "error": "Todos los campos son obligatorios."}), 400
    
    if len(password) < 4:
        return jsonify({"ok": False, "error": "La contraseña debe tener al menos 4 caracteres."}), 400
    
    connection = get_db_connection()
    if connection is None:
        return jsonify({
            "ok": False, 
            "error": "Error de conexión a la base de datos. Intenta nuevamente más tarde."
        }), 500
    
    try:
        with connection.cursor() as cursor:
            # Verificar si el email ya existe en usuarios
            cursor.execute("SELECT id FROM usuarios WHERE email = %s", (email,))
            if cursor.fetchone():
                return jsonify({"ok": False, "error": "Este correo ya está registrado."}), 400
            
            # Insertar nuevo usuario
            sql = "INSERT INTO usuarios (nombre, email, password, rol) VALUES (%s, %s, %s, 'user')"
            cursor.execute(sql, (name, email, password))
            connection.commit()
            
            # Obtener el usuario recién creado
            cursor.execute("SELECT id, nombre, email, rol FROM usuarios WHERE email = %s", (email,))
            user = cursor.fetchone()
            
            if not user:
                return jsonify({"ok": False, "error": "Error al crear el usuario."}), 500
                
    except pymysql.MySQLError as e:
        print(f"❌ Error de MySQL en registro: {e}")
        error_message = "Error en la base de datos."
        if "Duplicate entry" in str(e):
            error_message = "Este correo ya está registrado."
        return jsonify({"ok": False, "error": error_message}), 500
    except Exception as e:
        print(f"❌ Error inesperado en registro: {e}")
        return jsonify({"ok": False, "error": "Error interno del servidor."}), 500
    finally:
        if connection:
            connection.close()
    
    # Establecer sesión
    session["user"] = {
        "id": user['id'],
        "name": user['nombre'],
        "email": user['email'],
        "role": user['rol']
    }
    session.permanent = True
    
    print(f"✅ Usuario registrado exitosamente: {user['nombre']}")
    return jsonify({
        "ok": True, 
        "user": session["user"],
        "message": "¡Cuenta creada exitosamente!"
    })

# --- API de login ---
@app.post("/api/login")
def api_login():
    data = request.get_json(force=True)
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    
    print(f"🔐 Intento de login: {email}")
    
    connection = get_db_connection()
    if connection is None:
        return jsonify({"ok": False, "error": "Error de conexión a la base de datos."}), 500
    
    try:
        with connection.cursor() as cursor:
            # Buscar en usuarios
            cursor.execute("SELECT id, nombre, email, password, rol FROM usuarios WHERE email = %s", (email,))
            user = cursor.fetchone()
            
            # Si no está en usuarios, buscar en administradores
            if not user:
                cursor.execute("SELECT id, nombre, email, password FROM administradores WHERE email = %s", (email,))
                admin = cursor.fetchone()
                if admin:
                    user = {
                        'id': admin['id'],
                        'nombre': admin['nombre'],
                        'email': admin['email'],
                        'password': admin['password'],
                        'rol': 'admin'
                    }
            
            # Verificar credenciales
            if user and user['password'] == password:
                session["user"] = {
                    "id": user['id'],
                    "name": user['nombre'],
                    "email": user['email'],
                    "role": user['rol']
                }
                session.permanent = True

                redirect_url = "/admin" if user['rol'] == "admin" else "/index"
                print(f"✅ Login exitoso: {user['nombre']}")
                return jsonify({
                    "ok": True,
                    "user": session["user"],
                    "redirect": redirect_url
                })
            else:
                print(f"❌ Credenciales incorrectas para: {email}")
                return jsonify({"ok": False, "error": "Credenciales inválidas."}), 401
                
    except Exception as e:
        print(f"❌ Error en login: {e}")
        return jsonify({"ok": False, "error": "Error del servidor."}), 500
    finally:
        if connection:
            connection.close()

@app.post("/api/logout")
def api_logout():
    session.pop("user", None)
    session.pop("cart", None)
    return jsonify({"ok": True})

@app.get("/api/session")
def api_session():
    return jsonify({"ok": True, "user": session.get("user")})

if __name__ == "__main__":
    print("🚀 Servidor Flask iniciado")
    app.run(debug=True, host="0.0.0.0", port=5000)