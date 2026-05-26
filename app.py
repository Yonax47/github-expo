# ==============================
# IMPORTACIONES
# ==============================

from flask import Flask, render_template, session, redirect, request
from flask_mail import Mail, Message
from db import get_connection
import bcrypt
import requests
from datetime import datetime, timedelta

# ==============================
# CREAR APP
# ==============================

app = Flask(__name__)
app.secret_key = "clave_secreta_sulpaa"

# ==============================
# CONFIGURACIÓN CORREO
# ==============================

app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True

# CORREO DEL SISTEMA
app.config['MAIL_USERNAME'] = 'sulpaaadministracion@gmail.com'

# PASSWORD APP GOOGLE
app.config['MAIL_PASSWORD'] = 'ukdw czsi uauj qyyf'

app.config['MAIL_DEFAULT_SENDER'] = 'sulpaaadministracion@gmail.com'

mail = Mail(app)

# ==============================
# ENVIAR CORREO
# ==============================

def enviar_correo_compra(destinatario, asunto, html):

    try:

        msg = Message(
            asunto,
            recipients=[destinatario]
        )

        msg.html = html

        mail.send(msg)

        print("✅ Correo enviado")

    except Exception as e:

        print("❌ Error enviando correo:", e)

# ==============================
# CONTADOR CARRITO
# ==============================

@app.context_processor
def contar_carrito():

    total = 0

    if 'carrito' in session:
        for item in session['carrito'].values():
            total += item['cantidad']

    return dict(contador_carrito=total)

# ==============================
# TEST CORREO
# ==============================

@app.route('/test_correo')
def test_correo():

    try:

        msg = Message(
            'Correo de prueba SULPAA',
            sender=app.config['MAIL_USERNAME'],
            recipients=['cs1305627@gmail.com']
        )

        msg.body = '''
Hola 👋

Este es un correo de prueba del sistema SULPAA.

Si recibiste este mensaje significa que Flask-Mail funciona correctamente.
        '''

        mail.send(msg)

        return "✅ Correo enviado correctamente"

    except Exception as e:
        return f"❌ Error: {str(e)}"

# ==============================
# INICIO
# ==============================

@app.route('/')
def inicio():

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Traer productos (puedes limitar a 3)
    cursor.execute("SELECT * FROM productos LIMIT 3")
    productos = cursor.fetchall()

    return render_template('index.html', productos=productos)

# ==============================
# TIENDA
# ==============================

@app.route('/tienda')
def tienda():

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM productos")
    productos = cursor.fetchall()

    return render_template('tienda.html', productos=productos)

# ==============================
# AGREGAR CARRITO
# ==============================

@app.route('/agregar/<int:id>')
def agregar(id):

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM productos WHERE id=%s", (id,))
    producto = cursor.fetchone()

    if producto['stock'] <= 0:
        return "❌ Sin stock"

    if 'carrito' not in session:
        session['carrito'] = {}

    carrito = session['carrito']

    if str(id) in carrito:

        if carrito[str(id)]['cantidad'] >= producto['stock']:
            return "❌ Stock máximo alcanzado"

        carrito[str(id)]['cantidad'] += 1

    else:
        carrito[str(id)] = {
            "nombre": producto['nombre'],
            "precio": float(producto['precio']),
            "imagen": producto['imagen'],
            "cantidad": 1
        }

    session['carrito'] = carrito

    return redirect('/tienda')

# ==============================
# CARRITO
# ==============================

@app.route('/carrito')
def carrito():
    return render_template('carrito.html', carrito=session.get('carrito', {}))

# ==============================
# AUMENTAR
# ==============================

@app.route('/aumentar/<id>')
def aumentar(id):

    carrito = session.get('carrito', {})

    if id in carrito:
        carrito[id]['cantidad'] += 1

    session['carrito'] = carrito

    return redirect('/carrito')

# ==============================
# DISMINUIR
# ==============================

@app.route('/disminuir/<id>')
def disminuir(id):

    carrito = session.get('carrito', {})

    if id in carrito:
        carrito[id]['cantidad'] -= 1

        if carrito[id]['cantidad'] <= 0:
            carrito.pop(id)

    session['carrito'] = carrito

    return redirect('/carrito')

# ==============================
# ELIMINAR
# ==============================

@app.route('/eliminar/<id>')
def eliminar(id):

    carrito = session.get('carrito', {})

    if id in carrito:
        carrito.pop(id)

    session['carrito'] = carrito

    return redirect('/carrito')

# ==============================
# CHECKOUT
# ==============================

@app.route('/checkout')
def checkout():

    if 'usuario' not in session:
        return redirect('/login')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    usuario_id = session['usuario']['id']

    # =========================
    # DATOS DEL USUARIO
    # =========================
    cursor.execute("""
        SELECT
            nombres,
            apellido_paterno,
            apellido_materno,
            direccion
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    usuario = cursor.fetchone()

    # =========================
    # DATOS FACTURACIÓN
    # =========================
    cursor.execute("""
        SELECT
            tipo,
            dni,
            ruc,
            razon_social,
            direccion_fiscal
        FROM datos_facturacion
        WHERE usuario_id = %s
    """, (usuario_id,))

    datos = cursor.fetchall()

    # =========================
    # SEPARAR PERSONA / EMPRESA
    # =========================
    persona = None
    empresa = None

    for d in datos:

        if d['tipo'] == 'persona' and not persona:
            persona = d

        elif d['tipo'] == 'empresa' and not empresa:
            empresa = d

    # =========================
    # DATOS PERSONA
    # =========================
    if persona:

        persona['dni'] = persona.get('dni') or ''

        # LOS NOMBRES VIENEN DE USUARIOS
        persona['nombres'] = usuario.get('nombres') or ''
        persona['apellido_paterno'] = usuario.get('apellido_paterno') or ''
        persona['apellido_materno'] = usuario.get('apellido_materno') or ''

    # =========================
    # DATOS EMPRESA
    # =========================
    if empresa:

        empresa['ruc'] = empresa.get('ruc') or ''
        empresa['razon_social'] = empresa.get('razon_social') or ''
        empresa['direccion_fiscal'] = empresa.get('direccion_fiscal') or ''

    # =========================
    # TEMPLATE
    # =========================
    return render_template(
        'checkout.html',
        usuario=usuario,
        persona=persona,
        empresa=empresa
    )

# ==============================
# PROCESAR COMPRA
# ==============================

@app.route('/procesar_compra', methods=['POST'])
def procesar_compra():

    if 'usuario' not in session:
        return redirect('/login')

    usuario_id = session['usuario']['id']

    tipo_entrega = request.form['tipo_entrega']
    direccion = request.form.get('direccion')
    metodo_pago = request.form['metodo_pago']

    carrito = session.get('carrito', {})

    if not carrito:
        return "❌ Carrito vacío"

    total = sum(item['precio'] * item['cantidad'] for item in carrito.values())

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # =========================
    # VALIDAR STOCK
    # =========================
    for id, item in carrito.items():

        cursor.execute(
            "SELECT stock FROM productos WHERE id=%s",
            (id,)
        )

        prod = cursor.fetchone()

        if not prod or prod['stock'] < item['cantidad']:
            return f"❌ Stock insuficiente para {item['nombre']}"

    # =========================
    # ESTADO PAGO
    # =========================
    estado_pago = "Pendiente" if metodo_pago == "efectivo" else "Pagado"

    # =========================
    # GUARDAR PEDIDO
    # =========================
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO pedidos
        (
            usuario_id,
            tipo_entrega,
            direccion,
            metodo_pago,
            total,
            pago,
            estado
        )
        VALUES (%s,%s,%s,%s,%s,%s,'Pendiente')
    """, (
        usuario_id,
        tipo_entrega,
        direccion,
        metodo_pago,
        total,
        estado_pago
    ))

    pedido_id = cursor.lastrowid

    # =========================
    # GUARDAR DETALLE
    # =========================
    for id, item in carrito.items():

        cursor.execute("""
            INSERT INTO detalle_pedido
            (pedido_id, producto_id, cantidad)
            VALUES (%s,%s,%s)
        """, (
            pedido_id,
            id,
            item['cantidad']
        ))

    # =========================
    # DESCONTAR STOCK
    # =========================
    for id, item in carrito.items():

        cursor.execute("""
            UPDATE productos
            SET stock = stock - %s
            WHERE id = %s
        """, (
            item['cantidad'],
            id
        ))

    conn.commit()

    # =========================
    # OBTENER USUARIO
    # =========================
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            correo,
            nombres,
            apellido_paterno,
            apellido_materno
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    usuario = cursor.fetchone()

    correo_usuario = usuario['correo']

    nombre_usuario = f"""
    {usuario['nombres']}
    {usuario['apellido_paterno'] or ''}
    {usuario['apellido_materno'] or ''}
    """.strip()

    # =========================
    # PRODUCTOS HTML
    # =========================
    productos_html = ""

    for item in carrito.values():

        subtotal = item['precio'] * item['cantidad']

        productos_html += f"""
        • {item['nombre']} <br>
        Cantidad: {item['cantidad']} <br>
        Subtotal: S/ {subtotal:.2f}<br><br>
        """

    # =========================
    # ENTREGA
    # =========================
    if tipo_entrega == "recojo":

        info_entrega = """
        📍 Recojo en tienda<br>
        Dirección: Julio Sumar 156, El Tambo - Perú
        """

    else:

        info_entrega = f"""
        🚚 Delivery programado<br>
        Dirección: {direccion}
        """

    # =========================
    # CORREO
    # =========================
    msg = Message(
        'Confirmación de compra - SULPAA',
        sender=app.config['MAIL_USERNAME'],
        recipients=[correo_usuario]
    )

    msg.html = f"""
    <h2>¡Gracias por tu compra en SULPAA! 🛒</h2>

    <p>
    Hola <strong>{nombre_usuario}</strong>,
    tu pedido fue registrado correctamente.
    </p>

    <hr>

    <h3>📦 Datos del pedido</h3>

    <b>Código pedido:</b> #{pedido_id}<br>
    <b>Método de pago:</b> {metodo_pago}<br>
    <b>Total:</b> S/ {total:.2f}<br><br>

    <h3>🛍 Productos</h3>

    {productos_html}

    <hr>

    <h3>🚚 Entrega</h3>

    {info_entrega}

    <br><br>

    <p>
    Gracias por confiar en SULPAA 💚
    </p>
    """

    mail.send(msg)

    # =========================
    # LIMPIAR CARRITO
    # =========================
    session.pop('carrito', None)

    return redirect('/mis_pedidos?ok=1')

# ==============================
# MIS PEDIDOS
# ==============================

@app.route('/mis_pedidos')
def mis_pedidos():

    if 'usuario' not in session:
        return redirect('/login')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            tipo_entrega,
            direccion,
            metodo_pago,
            total,
            pago,
            estado,
            fecha
        FROM pedidos
        WHERE usuario_id = %s
        ORDER BY fecha DESC
    """, (session['usuario']['id'],))

    pedidos = cursor.fetchall()

    return render_template(
        'mis_pedidos.html',
        pedidos=pedidos
    )

# ==============================
# PERFIL DE USUARIO
# ==============================

@app.route('/perfil')
def perfil():

    # 🔐 VALIDAR LOGIN
    if 'usuario' not in session:
        return redirect('/login')

    usuario_id = session['usuario']['id']

    # 🔗 CONEXIÓN
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # 📦 OBTENER USUARIO
    cursor.execute("""
        SELECT
            id,
            nombres,
            apellido_paterno,
            apellido_materno,
            correo,
            direccion,
            fecha_nacimiento,
            rol
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    usuario = cursor.fetchone()

    return render_template(
        'perfil.html',
        usuario=usuario
    )

# ==============================
# EDITAR PERFIL
# ==============================

@app.route('/editar_perfil', methods=['GET', 'POST'])
def editar_perfil():

    if 'usuario' not in session:
        return redirect('/login')

    usuario_id = session['usuario']['id']

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # =========================
    # GUARDAR CAMBIOS
    # =========================
    if request.method == 'POST':

        nombres = request.form.get('nombres')
        apellido_paterno = request.form.get('apellido_paterno')
        apellido_materno = request.form.get('apellido_materno')

        correo = request.form.get('correo')
        direccion = request.form.get('direccion')

        fecha_nacimiento = request.form.get('fecha_nacimiento')

        # =========================
        # ACTUALIZAR USUARIO
        # =========================
        cursor.execute("""
            UPDATE usuarios
            SET
                nombres = %s,
                apellido_paterno = %s,
                apellido_materno = %s,
                correo = %s,
                direccion = %s,
                fecha_nacimiento = %s
            WHERE id = %s
        """, (
            nombres,
            apellido_paterno,
            apellido_materno,
            correo,
            direccion,
            fecha_nacimiento,
            usuario_id
        ))

        conn.commit()

        # =========================
        # ACTUALIZAR SESIÓN
        # =========================
        session['usuario']['nombres'] = nombres
        session['usuario']['apellido_paterno'] = apellido_paterno
        session['usuario']['apellido_materno'] = apellido_materno
        session['usuario']['correo'] = correo

        return redirect('/perfil')

    # =========================
    # MOSTRAR DATOS
    # =========================
    cursor.execute("""
        SELECT
            id,
            nombres,
            apellido_paterno,
            apellido_materno,
            correo,
            direccion,
            fecha_nacimiento
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    usuario = cursor.fetchone()

    return render_template(
        'editar_perfil.html',
        usuario=usuario
    )

# ==============================
# REGISTRO
# ==============================

@app.route('/registro', methods=['GET', 'POST'])
def registro():

    mensaje = None

    if request.method == 'POST':

        # =========================
        # DATOS
        # =========================
        nombres = request.form.get('nombres')
        apellido_paterno = request.form.get('apellido_paterno')
        apellido_materno = request.form.get('apellido_materno')

        correo = request.form.get('correo')
        direccion = request.form.get('direccion')

        password = request.form.get('password')

        # =========================
        # VALIDAR CAMPOS
        # =========================
        if not nombres or not correo or not password:

            mensaje = "❌ Completa los campos obligatorios"

            return render_template(
                'registro.html',
                mensaje=mensaje
            )

        # =========================
        # PASSWORD ENCRIPTADO
        # =========================
        password_encriptado = bcrypt.hashpw(
            password.encode(),
            bcrypt.gensalt()
        )

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # =========================
        # VALIDAR CORREO
        # =========================
        cursor.execute("""
            SELECT id
            FROM usuarios
            WHERE correo = %s
        """, (correo,))

        existe = cursor.fetchone()

        if existe:

            mensaje = "❌ El correo ya está registrado"

            return render_template(
                'registro.html',
                mensaje=mensaje
            )

        # =========================
        # INSERTAR USUARIO
        # =========================
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO usuarios
            (
                nombres,
                apellido_paterno,
                apellido_materno,
                correo,
                direccion,
                password
            )
            VALUES (%s,%s,%s,%s,%s,%s)
        """, (
            nombres,
            apellido_paterno,
            apellido_materno,
            correo,
            direccion,
            password_encriptado
        ))

        conn.commit()

        return redirect('/login')

    return render_template(
        'registro.html',
        mensaje=mensaje
    )

# ==============================
# LOGIN
# ==============================

@app.route('/login', methods=['GET','POST'])
def login():

    mensaje = None

    if request.method == 'POST':

        # =========================
        # OBTENER IP
        # =========================
        ip = request.remote_addr

        correo = request.form['correo']
        password = request.form['password']

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # =========================
        # VALIDAR BLOQUEO
        # =========================
        cursor.execute("""
            SELECT *
            FROM bloqueos_ip
            WHERE ip = %s
        """, (ip,))

        bloqueo = cursor.fetchone()

        if bloqueo and bloqueo['bloqueado_hasta']:

            if bloqueo['bloqueado_hasta'] > datetime.now():

                return "❌ Demasiados intentos. Intenta nuevamente más tarde."

        # =========================
        # BUSCAR USUARIO
        # =========================
        cursor.execute("""
            SELECT *
            FROM usuarios
            WHERE correo=%s
        """, (correo,))

        usuario = cursor.fetchone()

        # =========================
        # LOGIN CORRECTO
        # =========================
        if usuario and bcrypt.checkpw(password.encode(), usuario['password'].encode()):

            # 🔥 LIMPIAR BLOQUEOS
            cursor.execute("""
                DELETE FROM bloqueos_ip
                WHERE ip = %s
            """, (ip,))

            conn.commit()

            # =========================
            # NOMBRE COMPLETO
            # =========================
            nombre_completo = ""

            if usuario.get('tipo_cliente') == "empresa":

                nombre_completo = usuario.get('nombres') or ""

            else:

                nombre_completo = f"{usuario.get('nombres','')} {usuario.get('apellido_paterno','')} {usuario.get('apellido_materno','')}".strip()

            # =========================
            # SESIÓN
            # =========================
            session['usuario'] = {

                "id": usuario['id'],

                "nombres": usuario.get('nombres'),
                "apellido_paterno": usuario.get('apellido_paterno'),
                "apellido_materno": usuario.get('apellido_materno'),

                "tipo_cliente": usuario.get('tipo_cliente'),
                "dni": usuario.get('dni'),
                "ruc": usuario.get('ruc'),

                "nombre": nombre_completo,

                "rol": usuario['rol']
            }

            return redirect('/')

        # =========================
        # LOGIN INCORRECTO
        # =========================
        else:

            # Buscar IP
            cursor.execute("""
                SELECT *
                FROM bloqueos_ip
                WHERE ip = %s
            """, (ip,))

            registro = cursor.fetchone()

            # =========================
            # SI NO EXISTE
            # =========================
            if not registro:

                cursor.execute("""
                    INSERT INTO bloqueos_ip (ip, intentos)
                    VALUES (%s, 1)
                """, (ip,))

            # =========================
            # SI YA EXISTE
            # =========================
            else:

                intentos = registro['intentos'] + 1

                # BLOQUEAR
                if intentos >= 5:

                    bloqueo_hasta = datetime.now() + timedelta(minutes=3)

                    cursor.execute("""
                        UPDATE bloqueos_ip
                        SET intentos=%s,
                            bloqueado_hasta=%s
                        WHERE ip=%s
                    """, (
                        intentos,
                        bloqueo_hasta,
                        ip
                    ))

                    conn.commit()

                    return "❌ IP bloqueada por 10 minutos"

                # SOLO AUMENTAR
                else:

                    cursor.execute("""
                        UPDATE bloqueos_ip
                        SET intentos=%s
                        WHERE ip=%s
                    """, (
                        intentos,
                        ip
                    ))

            conn.commit()

            mensaje = "❌ Datos incorrectos"

    return render_template('login.html', mensaje=mensaje)

# ==============================
# LOGOUT
# ==============================

@app.route('/logout')
def logout():
    session.pop('usuario', None)
    return redirect('/')

# ==============================
# ADMIN PANEL
# ==============================

@app.route('/admin')
def admin():

    if 'usuario' not in session or session['usuario']['rol'] != 'admin':
        return redirect('/login')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # =========================
    # TOTAL VENTAS
    # =========================
    cursor.execute("SELECT SUM(total) as total_ventas FROM pedidos")
    ventas = cursor.fetchone()['total_ventas'] or 0

    # =========================
    # TOTAL PEDIDOS
    # =========================
    cursor.execute("SELECT COUNT(*) as total_pedidos FROM pedidos")
    pedidos = cursor.fetchone()['total_pedidos']

    # =========================
    # TOTAL CLIENTES
    # =========================
    cursor.execute("SELECT COUNT(*) as total_clientes FROM usuarios WHERE rol='cliente'")
    clientes = cursor.fetchone()['total_clientes']

    # =========================
    # STOCK BAJO
    # =========================
    cursor.execute("SELECT COUNT(*) as stock_bajo FROM productos WHERE stock <= 5")
    stock_bajo = cursor.fetchone()['stock_bajo']

    # =========================
    # PRODUCTOS MÁS VENDIDOS
    # =========================
    cursor.execute("""
        SELECT pr.nombre, SUM(dp.cantidad) as total_vendidos
        FROM detalle_pedido dp
        JOIN productos pr ON dp.producto_id = pr.id
        GROUP BY dp.producto_id
        ORDER BY total_vendidos DESC
        LIMIT 5
    """)
    productos_top = cursor.fetchall()

    # =========================
    # ÚLTIMOS PEDIDOS (CORREGIDO)
    # =========================
    cursor.execute("""
        SELECT 
            p.total, 
            p.pago,

            -- 🆕 NOMBRE DINÁMICO
            CASE 
                WHEN u.tipo_cliente = 'empresa' THEN u.nombres
                ELSE CONCAT(
                COALESCE(u.nombres,''),' ',
                COALESCE(u.apellido_paterno,''),' ',
                COALESCE(u.apellido_materno,'')
                )
            END as nombre

        FROM pedidos p
        JOIN usuarios u ON p.usuario_id = u.id
        ORDER BY p.fecha DESC
        LIMIT 5
    """)
    ultimos_pedidos = cursor.fetchall()

    # =========================
    # VENTAS POR DÍA
    # =========================
    cursor.execute("""
        SELECT DATE(fecha) as fecha, SUM(total) as total
        FROM pedidos
        GROUP BY DATE(fecha)
        ORDER BY fecha ASC
    """)
    ventas_por_dia = cursor.fetchall()

    return render_template(
        'admin.html',
        ventas=ventas,
        pedidos=pedidos,
        clientes=clientes,
        stock_bajo=stock_bajo,
        productos_top=productos_top,
        ultimos_pedidos=ultimos_pedidos,
        ventas_por_dia=ventas_por_dia
    )

# ==============================
# ADMIN PRODUCTOS
# ==============================

@app.route('/admin/productos')
def admin_productos():

    if 'usuario' not in session:
        return redirect('/login')

    if session['usuario']['rol'] != 'admin':
        return redirect('/')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM productos
        ORDER BY id DESC
    """)

    productos = cursor.fetchall()

    return render_template(
        'admin_productos.html',
        productos=productos
    )

# ==============================
# EDITAR PRODUCTO (FORM)
# ==============================

@app.route('/admin/editar_producto/<int:id>')
def editar_producto(id):

    if 'usuario' not in session:
        return redirect('/login')

    if session['usuario']['rol'] != 'admin':
        return redirect('/')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM productos
        WHERE id = %s
    """, (id,))

    producto = cursor.fetchone()

    # VALIDAR EXISTENCIA
    if not producto:
        return "❌ Producto no encontrado"

    return render_template(
        'editar_producto.html',
        producto=producto
    )

# ==============================
# ACTUALIZAR PRODUCTO
# ==============================

@app.route('/admin/actualizar_producto/<int:id>', methods=['POST'])
def actualizar_producto(id):

    if 'usuario' not in session:
        return redirect('/login')

    if session['usuario']['rol'] != 'admin':
        return redirect('/')

    nombre = request.form.get('nombre')
    precio = request.form.get('precio')
    stock = request.form.get('stock')

    # =========================
    # VALIDACIONES
    # =========================
    if not nombre or not precio or not stock:
        return "❌ Todos los campos son obligatorios"

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE productos
        SET
            nombre = %s,
            precio = %s,
            stock = %s
        WHERE id = %s
    """, (
        nombre,
        precio,
        stock,
        id
    ))

    conn.commit()

    return redirect('/admin/productos')

# ==============================
# NUEVO PRODUCTO
# ==============================

@app.route('/admin/nuevo_producto')
def nuevo_producto():

    if 'usuario' not in session:
        return redirect('/login')

    if session['usuario']['rol'] != 'admin':
        return redirect('/')

    return render_template('nuevo_producto.html')

# ==============================
# GUARDAR PRODUCTO
# ==============================

@app.route('/admin/guardar_producto', methods=['POST'])
def guardar_producto():

    if 'usuario' not in session:
        return redirect('/login')

    if session['usuario']['rol'] != 'admin':
        return redirect('/')

    # =========================
    # OBTENER DATOS
    # =========================
    nombre = request.form.get('nombre')
    precio = request.form.get('precio')
    stock = request.form.get('stock')
    imagen = request.form.get('imagen')

    # =========================
    # VALIDACIONES
    # =========================
    if not nombre or not precio or not stock:
        return "❌ Todos los campos son obligatorios"

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO productos
        (
            nombre,
            precio,
            stock,
            imagen
        )
        VALUES (%s, %s, %s, %s)
    """, (
        nombre,
        precio,
        stock,
        imagen
    ))

    conn.commit()

    return redirect('/admin/productos')

# ==============================
# ADMIN PEDIDOS
# ==============================

@app.route('/admin/pedidos')
def admin_pedidos():

    if 'usuario' not in session:
        return redirect('/login')

    if session['usuario']['rol'] != 'admin':
        return redirect('/')

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT 
            p.*,

            CONCAT(
                u.nombres,
                ' ',
                u.apellido_paterno,
                ' ',
                u.apellido_materno
            ) AS nombre,

            u.correo

        FROM pedidos p

        JOIN usuarios u
            ON p.usuario_id = u.id

        ORDER BY p.fecha DESC
    """)

    pedidos = cursor.fetchall()

    return render_template(
        'admin_pedidos.html',
        pedidos=pedidos
    )


# =========================
# VER DATOS DE FACTURACIÓN
# =========================

@app.route('/datos_facturacion')
def datos_facturacion():

    if 'usuario' not in session:
        return redirect('/login')

    usuario_id = session['usuario']['id']

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM datos_facturacion
        WHERE usuario_id = %s
    """, (usuario_id,))

    datos = cursor.fetchall()

    return render_template(
        'datos_facturacion.html',
        datos=datos
    )

# =========================
# AGREGAR / ACTUALIZAR DATOS
# =========================

@app.route('/agregar_dato', methods=['GET', 'POST'])
def agregar_dato():

    if 'usuario' not in session:
        return redirect('/login')

    usuario_id = session['usuario']['id']

    conn = get_connection()
    cursor = conn.cursor()

    if request.method == 'POST':

        # =========================
        # DATOS
        # =========================
        tipo = request.form.get('tipo')

        dni = request.form.get('dni')
        ruc = request.form.get('ruc')

        razon_social = request.form.get('razon_social')
        direccion_fiscal = request.form.get('direccion_fiscal')

        # =========================
        # VALIDACIONES
        # =========================
        if tipo == "persona" and not dni:
            return "❌ Debes ingresar un DNI"

        if tipo == "empresa" and not ruc:
            return "❌ Debes ingresar un RUC"

        # =========================
        # LIMPIEZA
        # =========================
        if tipo == "persona":

            ruc = None
            razon_social = None
            direccion_fiscal = None

        else:

            dni = None

        # =========================
        # INSERTAR O ACTUALIZAR
        # =========================
        cursor.execute("""
            INSERT INTO datos_facturacion
            (
                usuario_id,
                tipo,
                dni,
                ruc,
                razon_social,
                direccion_fiscal
            )
            VALUES (%s,%s,%s,%s,%s,%s)

            ON DUPLICATE KEY UPDATE

                dni = VALUES(dni),
                ruc = VALUES(ruc),
                razon_social = VALUES(razon_social),
                direccion_fiscal = VALUES(direccion_fiscal)
        """, (
            usuario_id,
            tipo,
            dni,
            ruc,
            razon_social,
            direccion_fiscal
        ))

        conn.commit()

        return redirect('/datos_facturacion')

    return render_template('agregar_dato.html')




# ==============================
# API DNI REAL - APISPERU
# ==============================

@app.route('/api/dni/<dni>')
def api_dni(dni):

    if len(dni) != 8:
        return {
            "error": "DNI inválido"
        }

    token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJlbWFpbCI6ImkyNTEyNjA5QGNvbnRpbmVudGFsLmVkdS5wZSJ9.8r02uAbVIfdqI_0rrtQ390o9E4aLdPifRg1qG_5T4aQ"

    url = f"https://dniruc.apisperu.com/api/v1/dni/{dni}?token={token}"

    response = requests.get(url)

    data = response.json()

    return data

# ==============================
# API RUC REAL - APISPERU
# ==============================

@app.route('/api/ruc/<ruc>')
def api_ruc(ruc):

    if len(ruc) != 11:
        return {
            "error": "RUC inválido"
        }

    token = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJlbWFpbCI6ImkyNTEyNjA5QGNvbnRpbmVudGFsLmVkdS5wZSJ9.8r02uAbVIfdqI_0rrtQ390o9E4aLdPifRg1qG_5T4aQ"

    url = f"https://dniruc.apisperu.com/api/v1/ruc/{ruc}?token={token}"

    response = requests.get(url)

    data = response.json()

    return data

# ==============================
# EJECUTAR
# ==============================

if __name__ == '__main__':
    app.run(debug=True)