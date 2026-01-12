from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from database import get_connection
from datetime import datetime, date, timedelta
from decimal import Decimal
import functools
from fpdf import FPDF
import io
import csv
from flask import make_response

app = Flask(__name__)
app.secret_key = "clave_secreta_123"

def safe_text(text):
    if text is None:
        return ""
    return str(text).encode("latin-1", "ignore").decode("latin-1")


# ---------------- LOGIN ----------------

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = request.form["usuario"]
        clave = request.form["clave"]

        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, usuario FROM usuarios WHERE usuario=%s AND clave=%s", (usuario, clave))
        user = cur.fetchone()
        cur.close()
        conn.close()

        if user:
            session["usuario"] = usuario
            session["user_id"] = user[0]
            session["login_time"] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            return redirect(url_for("menu_principal"))
        else:
            return render_template("login.html", error="Usuario o clave incorrectos")

    return render_template("login.html")


# ---------------- MENÚ PRINCIPAL ----------------

@app.route("/menu")
def menu_principal():
    if "usuario" not in session:
        return redirect(url_for("login"))
    
    conn = get_connection()
    cur = conn.cursor()
    
    # Inicializar variables con valores por defecto
    total_usuarios = total_clientes = total_productos = total_proveedores = 0
    
    try:
        # Obtener estadísticas básicas
        cur.execute("SELECT COUNT(*) FROM usuarios")
        total_usuarios = cur.fetchone()[0]
        
        cur.execute("SELECT COUNT(*) FROM clientes")
        total_clientes = cur.fetchone()[0]
        
        cur.execute("SELECT COUNT(*) FROM productos")
        total_productos = cur.fetchone()[0]
        
        cur.execute("SELECT COUNT(*) FROM proveedores")
        total_proveedores = cur.fetchone()[0]
        
    except Exception as e:
        print(f"Error obteniendo estadísticas: {e}")
    
    finally:
        cur.close()
        conn.close()
    
    # Pasar la hora actual al template
    hora_actual = datetime.now().strftime('%H:%M:%S')
    return render_template("menu.html", 
                          usuario=session["usuario"], 
                          hora_actual=hora_actual,
                          login_time=session.get("login_time", "No registrado"),
                          total_usuarios=total_usuarios,
                          total_clientes=total_clientes,
                          total_productos=total_productos,
                          total_proveedores=total_proveedores)


# ----------- REGISTRO / CRUD USUARIOS ------------

@app.route("/registro", methods=["GET", "POST"])
def registro():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    # Guardar nuevo usuario
    if request.method == "POST" and "id" not in request.form:
        usuario = request.form["usuario"]
        clave = request.form["clave"]

        cur.execute("INSERT INTO usuarios (usuario, clave, fecha_creacion) VALUES (%s, %s, NOW())",
                    (usuario, clave))
        conn.commit()

    # Obtener lista de usuarios
    cur.execute("SELECT id, usuario, clave, fecha_creacion FROM usuarios ORDER BY id DESC")
    usuarios = cur.fetchall()

    # Obtener total de usuarios
    cur.execute("SELECT COUNT(*) FROM usuarios")
    total_usuarios = cur.fetchone()[0]

    cur.close()
    conn.close()

    return render_template("registro.html", usuarios=usuarios, total_usuarios=total_usuarios)


# ----------- GESTIÓN DE CLIENTES ------------

@app.route("/clientes", methods=["GET", "POST"])
def clientes():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None
    cliente_editar = None
    es_edicion = False

    # Verificar acción (nuevo, editar, eliminar)
    accion = request.args.get('accion', 'listar')
    cliente_id = request.args.get('id', type=int)

    # Cargar cliente para editar
    if accion == 'editar' and cliente_id:
        cur.execute("SELECT * FROM clientes WHERE id_cliente = %s", (cliente_id,))
        cliente_editar = cur.fetchone()
        if cliente_editar:
            es_edicion = True

    # Agregar nuevo cliente o editar existente
    if request.method == "POST":
        # Obtener datos del formulario
        nombre = request.form["nombre"]
        apellido = request.form.get("apellido", "")
        cedula_ruc = request.form.get("cedula_ruc", "")
        telefono = request.form.get("telefono", "")
        correo = request.form.get("correo", "")
        direccion = request.form.get("direccion", "")
        
        # Verificar si es edición (viene con cliente_id)
        if 'cliente_id' in request.form and request.form['cliente_id']:
            cliente_id = int(request.form['cliente_id'])
            
            # Verificar si la cédula/RUC ya existe en otro cliente
            cur.execute("SELECT id_cliente FROM clientes WHERE cedula_ruc = %s AND id_cliente != %s", 
                       (cedula_ruc, cliente_id))
            if cur.fetchone():
                mensaje = {"tipo": "error", "texto": f"La cédula/RUC '{cedula_ruc}' ya existe en otro cliente"}
            else:
                cur.execute("""
                    UPDATE clientes 
                    SET nombre = %s, apellido = %s, cedula_ruc = %s, telefono = %s, 
                        correo = %s, direccion = %s
                    WHERE id_cliente = %s
                """, (nombre, apellido, cedula_ruc, telefono, correo, direccion, cliente_id))
                conn.commit()
                mensaje = {"tipo": "success", "texto": "Cliente actualizado correctamente"}
                es_edicion = False  # Resetear después de editar
                
        else:  # Nuevo cliente
            # Validaciones
            if not nombre or not cedula_ruc:
                mensaje = {"tipo": "error", "texto": "Los campos Nombre y Cédula/RUC son obligatorios"}
            else:
                # Verificar si la cédula/RUC ya existe
                cur.execute("SELECT id_cliente FROM clientes WHERE cedula_ruc = %s", (cedula_ruc,))
                if cur.fetchone():
                    mensaje = {"tipo": "error", "texto": f"La cédula/RUC '{cedula_ruc}' ya está registrada"}
                else:
                    cur.execute("""
                        INSERT INTO clientes (nombre, apellido, cedula_ruc, telefono, correo, direccion) 
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (nombre, apellido, cedula_ruc, telefono, correo, direccion))
                    conn.commit()
                    mensaje = {"tipo": "success", "texto": "Cliente agregado correctamente"}

    # Eliminar cliente
    elif accion == 'eliminar' and cliente_id:
        # Verificar si el cliente tiene ventas asociadas
        cur.execute("SELECT COUNT(*) FROM ventas_cabecera WHERE id_cliente = %s", (cliente_id,))
        ventas_asociadas = cur.fetchone()[0]
        
        if ventas_asociadas > 0:
            mensaje = {"tipo": "error", "texto": f"No se puede eliminar el cliente porque tiene {ventas_asociadas} venta(s) asociada(s)"}
        else:
            cur.execute("DELETE FROM clientes WHERE id_cliente = %s", (cliente_id,))
            conn.commit()
            mensaje = {"tipo": "success", "texto": "Cliente eliminado correctamente"}

    # Obtener lista de clientes
    cur.execute("""
        SELECT id_cliente, nombre, apellido, cedula_ruc, telefono, correo, direccion, 
               TO_CHAR(fecha_registro, 'DD/MM/YYYY HH24:MI') as fecha_formateada
        FROM clientes 
        ORDER BY id_cliente DESC
    """)
    clientes = cur.fetchall()

    # Obtener total de clientes
    cur.execute("SELECT COUNT(*) FROM clientes")
    total_clientes = cur.fetchone()[0]

    cur.close()
    conn.close()

    return render_template("clientes.html", 
                          clientes=clientes, 
                          total_clientes=total_clientes,
                          mensaje=mensaje,
                          cliente_editar=cliente_editar,
                          es_edicion=es_edicion)


# ----------- GESTIÓN DE PROVEEDORES ------------

@app.route("/proveedores", methods=["GET", "POST"])
def proveedores():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None
    proveedor_editar = None
    es_edicion = False

    # Verificar acción
    accion = request.args.get('accion', 'listar')
    proveedor_id = request.args.get('id', type=int)

    # Cargar proveedor para editar
    if accion == 'editar' and proveedor_id:
        cur.execute("SELECT * FROM proveedores WHERE id_proveedor = %s", (proveedor_id,))
        proveedor_editar = cur.fetchone()
        if proveedor_editar:
            es_edicion = True

    # Agregar o editar proveedor
    if request.method == "POST":
        # Obtener datos del formulario
        nombre_empresa = request.form["nombre_empresa"]
        contacto = request.form.get("contacto", "")
        telefono = request.form.get("telefono", "")
        correo = request.form.get("correo", "")
        direccion = request.form.get("direccion", "")
        ruc = request.form.get("ruc", "")
        
        # Verificar si es edición (viene con proveedor_id)
        if 'proveedor_id' in request.form and request.form['proveedor_id']:
            proveedor_id = int(request.form['proveedor_id'])
            
            # Verificar si el RUC ya existe en otro proveedor
            cur.execute("SELECT id_proveedor FROM proveedores WHERE ruc = %s AND id_proveedor != %s", 
                       (ruc, proveedor_id))
            if cur.fetchone():
                mensaje = {"tipo": "error", "texto": f"El RUC '{ruc}' ya existe en otro proveedor"}
            else:
                cur.execute("""
                    UPDATE proveedores 
                    SET nombre_empresa = %s, contacto = %s, telefono = %s, 
                        correo = %s, direccion = %s, ruc = %s
                    WHERE id_proveedor = %s
                """, (nombre_empresa, contacto, telefono, correo, direccion, ruc, proveedor_id))
                conn.commit()
                mensaje = {"tipo": "success", "texto": "Proveedor actualizado correctamente"}
                es_edicion = False  # Resetear después de editar
                
        else:  # Nuevo proveedor
            # Validaciones
            if not nombre_empresa or not ruc:
                mensaje = {"tipo": "error", "texto": "Los campos Empresa y RUC son obligatorios"}
            else:
                # Verificar si el RUC ya existe
                cur.execute("SELECT id_proveedor FROM proveedores WHERE ruc = %s", (ruc,))
                if cur.fetchone():
                    mensaje = {"tipo": "error", "texto": f"El RUC '{ruc}' ya está registrado"}
                else:
                    cur.execute("""
                        INSERT INTO proveedores (nombre_empresa, contacto, telefono, correo, direccion, ruc) 
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (nombre_empresa, contacto, telefono, correo, direccion, ruc))
                    conn.commit()
                    mensaje = {"tipo": "success", "texto": "Proveedor agregado correctamente"}

    # Eliminar proveedor
    elif accion == 'eliminar' and proveedor_id:
        # Verificar si el proveedor tiene productos asociados
        cur.execute("SELECT COUNT(*) FROM productos WHERE id_proveedor = %s", (proveedor_id,))
        productos_asociados = cur.fetchone()[0]
        
        if productos_asociados > 0:
            mensaje = {"tipo": "error", "texto": f"No se puede eliminar el proveedor porque tiene {productos_asociados} producto(s) asociado(s)"}
        else:
            cur.execute("DELETE FROM proveedores WHERE id_proveedor = %s", (proveedor_id,))
            conn.commit()
            mensaje = {"tipo": "success", "texto": "Proveedor eliminado correctamente"}

    # Obtener lista de proveedores
    cur.execute("""
        SELECT id_proveedor, nombre_empresa, contacto, telefono, correo, direccion, ruc,
               TO_CHAR(fecha_registro, 'DD/MM/YYYY HH24:MI') as fecha_formateada
        FROM proveedores 
        ORDER BY id_proveedor DESC
    """)
    proveedores = cur.fetchall()

    # Obtener total de proveedores
    cur.execute("SELECT COUNT(*) FROM proveedores")
    total_proveedores = cur.fetchone()[0]

    cur.close()
    conn.close()

    return render_template("proveedores.html", 
                          proveedores=proveedores, 
                          total_proveedores=total_proveedores,
                          mensaje=mensaje,
                          proveedor_editar=proveedor_editar,
                          es_edicion=es_edicion)


# ----------- GESTIÓN DE PRODUCTOS ------------
@app.route("/productos", methods=["GET", "POST"])
def productos():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None
    producto_editar = None
    es_edicion = False

    # Verificar acción (nuevo, editar, eliminar)
    accion = request.args.get('accion', 'listar')
    producto_id = request.args.get('id', type=int)

    # Obtener lista de proveedores para el combobox
    cur.execute("SELECT id_proveedor, nombre_empresa FROM proveedores ORDER BY nombre_empresa")
    proveedores = cur.fetchall()

    # Cargar producto para editar
    if accion == 'editar' and producto_id:
        cur.execute("""
            SELECT p.*, pr.nombre_empresa 
            FROM productos p 
            LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor 
            WHERE p.id_producto = %s
        """, (producto_id,))
        producto_editar = cur.fetchone()
        if producto_editar:
            es_edicion = True

    # Agregar nuevo producto o editar existente
    if request.method == "POST":
        # Obtener datos del formulario
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        precio_compra_str = request.form.get("precio_compra", "").strip()
        precio_venta_str = request.form.get("precio_venta", "").strip()
        id_proveedor = request.form.get("id_proveedor", type=int)
        
        # Validaciones básicas
        if not nombre or not precio_compra_str or not precio_venta_str or not id_proveedor:
            mensaje = {"tipo": "error", "texto": "Todos los campos obligatorios deben ser completados"}
        else:
            try:
                precio_compra = float(precio_compra_str)
                precio_venta = float(precio_venta_str)
                
                if precio_compra <= 0 or precio_venta <= 0:
                    mensaje = {"tipo": "error", "texto": "Los precios deben ser mayores a cero"}
                elif precio_venta < precio_compra:
                    mensaje = {"tipo": "error", "texto": "El precio de venta no puede ser menor al de compra"}
                else:
                    # Verificar si es edición
                    if 'producto_id' in request.form and request.form['producto_id']:
                        producto_id_editar = int(request.form['producto_id'])
                        
                        # Verificar si el nombre ya existe en otro producto
                        cur.execute("SELECT id_producto FROM productos WHERE nombre = %s AND id_producto != %s", 
                                   (nombre, producto_id_editar))
                        if cur.fetchone():
                            mensaje = {"tipo": "error", "texto": f"El nombre '{nombre}' ya existe en otro producto"}
                        else:
                            cur.execute("""
                                UPDATE productos 
                                SET nombre = %s, descripcion = %s, precio_compra = %s, 
                                    precio_venta = %s, id_proveedor = %s
                                WHERE id_producto = %s
                            """, (nombre, descripcion, precio_compra, precio_venta, id_proveedor, producto_id_editar))
                            conn.commit()
                            mensaje = {"tipo": "success", "texto": "Producto actualizado correctamente"}
                            es_edicion = False
                            
                    else:  # Nuevo producto
                        # Verificar si el nombre ya existe
                        cur.execute("SELECT id_producto FROM productos WHERE nombre = %s", (nombre,))
                        if cur.fetchone():
                            mensaje = {"tipo": "error", "texto": f"El nombre '{nombre}' ya está registrado"}
                        else:
                            cur.execute("""
                                INSERT INTO productos (nombre, descripcion, precio_compra, precio_venta, id_proveedor) 
                                VALUES (%s, %s, %s, %s, %s)
                            """, (nombre, descripcion, precio_compra, precio_venta, id_proveedor))
                            conn.commit()
                            mensaje = {"tipo": "success", "texto": "Producto agregado correctamente"}
                            
            except ValueError:
                mensaje = {"tipo": "error", "texto": "Los precios deben ser números válidos"}

    # Eliminar producto
    elif accion == 'eliminar' and producto_id:
        # Verificar si el producto tiene ventas asociadas
        cur.execute("SELECT COUNT(*) FROM ventas_detalle WHERE id_producto = %s", (producto_id,))
        ventas_asociadas = cur.fetchone()[0]
        
        if ventas_asociadas > 0:
            mensaje = {"tipo": "error", "texto": f"No se puede eliminar el producto porque tiene {ventas_asociadas} venta(s) asociada(s)"}
        else:
            cur.execute("DELETE FROM productos WHERE id_producto = %s", (producto_id,))
            conn.commit()
            mensaje = {"tipo": "success", "texto": "Producto eliminado correctamente"}

    # Obtener lista de productos con información del proveedor y stock calculado
    cur.execute("""
        SELECT 
            p.id_producto, 
            p.nombre, 
            p.descripcion, 
            p.precio_compra, 
            p.precio_venta,
            p.id_proveedor, 
            pr.nombre_empresa,
            TO_CHAR(p.fecha_registro, 'DD/MM/YYYY HH24:MI') as fecha_formateada,
            -- Calcular stock basado en movimientos de inventario
            COALESCE(
                (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
                 FROM inventario 
                 WHERE id_producto = p.id_producto),
                0
            ) as stock
        FROM productos p
        LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
        GROUP BY p.id_producto, p.nombre, p.descripcion, p.precio_compra, 
                 p.precio_venta, p.id_proveedor, pr.nombre_empresa, p.fecha_registro
        ORDER BY p.id_producto DESC
    """)
    productos_lista = cur.fetchall()

    # Obtener total de productos
    cur.execute("SELECT COUNT(*) FROM productos")
    total_productos = cur.fetchone()[0]

    cur.close()
    conn.close()

    return render_template("productos.html", 
                          productos=productos_lista, 
                          proveedores=proveedores,
                          total_productos=total_productos,
                          mensaje=mensaje,
                          producto_editar=producto_editar,
                          es_edicion=es_edicion)


# ----------- GESTIÓN DE VENTAS ------------
@app.route("/ventas", methods=["GET", "POST"])
def ventas():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None
    detalles_venta = session.get('detalles_venta', [])
    total_venta = sum(item['subtotal'] for item in detalles_venta) if detalles_venta else 0

    # Obtener clientes para combobox
    cur.execute("SELECT id_cliente, nombre, apellido FROM clientes ORDER BY nombre")
    clientes = cur.fetchall()

    # Obtener productos CON STOCK CALCULADO
    cur.execute("""
        SELECT p.id_producto, p.nombre, p.precio_venta, 
               COALESCE(
                   (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
                    FROM inventario 
                    WHERE id_producto = p.id_producto), 
                   0
               ) as stock
        FROM productos p
        ORDER BY p.nombre
    """)
    productos = cur.fetchall()

    # Métodos de pago
    metodos_pago = ["EFECTIVO", "TARJETA CRÉDITO", "TARJETA DÉBITO", "TRANSFERENCIA", "CHEQUE"]

    # AGREGAR PRODUCTO A VENTA
    if request.method == "POST" and 'agregar_producto' in request.form:
        try:
            producto_id = request.form.get("producto_id", type=int)
            cantidad = request.form.get("cantidad", type=int)
            precio_unitario = request.form.get("precio_unitario", type=float)
            
            if producto_id and cantidad and precio_unitario:
                # Buscar el producto
                producto_info = None
                for p in productos:
                    if p[0] == producto_id:
                        producto_info = p
                        break
                
                if producto_info:
                    # Verificar stock
                    stock_actual = producto_info[3]
                    if cantidad <= 0:
                        mensaje = {"tipo": "error", "texto": "La cantidad debe ser mayor a cero"}
                    elif precio_unitario <= 0:
                        mensaje = {"tipo": "error", "texto": "El precio debe ser mayor a cero"}
                    elif stock_actual < cantidad:
                        mensaje = {"tipo": "error", "texto": f"Stock insuficiente. Disponible: {stock_actual}"}
                    else:
                        # Calcular subtotal
                        subtotal = cantidad * precio_unitario
                        
                        # Verificar si ya existe en detalles
                        producto_existente = False
                        for i, detalle in enumerate(detalles_venta):
                            if detalle['producto_id'] == producto_id:
                                # Verificar stock total si se actualiza
                                nueva_cantidad = detalle['cantidad'] + cantidad
                                if nueva_cantidad > stock_actual:
                                    mensaje = {"tipo": "error", "texto": f"Stock insuficiente. Disponible: {stock_actual}, Solicitado: {nueva_cantidad}"}
                                else:
                                    # Actualizar existente
                                    detalles_venta[i]['cantidad'] = nueva_cantidad
                                    detalles_venta[i]['precio_unitario'] = precio_unitario
                                    detalles_venta[i]['subtotal'] = detalles_venta[i]['cantidad'] * precio_unitario
                                    producto_existente = True
                                    mensaje = {"tipo": "success", "texto": f"Cantidad actualizada para {producto_info[1]}"}
                                break
                        
                        if not producto_existente and not mensaje:
                            # Agregar nuevo producto
                            detalles_venta.append({
                                'producto_id': producto_id,
                                'nombre': producto_info[1],
                                'cantidad': cantidad,
                                'precio_unitario': precio_unitario,
                                'subtotal': subtotal
                            })
                            mensaje = {"tipo": "success", "texto": f"Producto {producto_info[1]} agregado"}
                        
                        # Actualizar total y guardar en sesión
                        if not mensaje or mensaje['tipo'] == 'success':
                            total_venta = sum(item['subtotal'] for item in detalles_venta)
                            session['detalles_venta'] = detalles_venta
                            
                else:
                    mensaje = {"tipo": "error", "texto": "Producto no encontrado"}
            else:
                mensaje = {"tipo": "error", "texto": "Complete todos los campos del producto"}
                
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error: {str(e)}"}

    # QUITAR PRODUCTO DE VENTA
    elif request.method == "POST" and 'quitar_producto' in request.form:
        try:
            indice = request.form.get("indice_producto", type=int)
            if indice is not None and 0 <= indice < len(detalles_venta):
                producto_removido = detalles_venta.pop(indice)
                session['detalles_venta'] = detalles_venta
                total_venta = sum(item['subtotal'] for item in detalles_venta)
                mensaje = {"tipo": "success", "texto": f"Producto {producto_removido['nombre']} removido"}
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error: {str(e)}"}

    # LIMPIAR VENTA
    elif request.method == "POST" and 'limpiar_venta' in request.form:
        session.pop('detalles_venta', None)
        detalles_venta = []
        total_venta = 0
        mensaje = {"tipo": "info", "texto": "Venta limpiada"}

    # REGISTRAR VENTA
    elif request.method == "POST" and 'registrar_venta' in request.form:
        try:
            cliente_id = request.form.get("cliente_id", type=int)
            metodo_pago = request.form.get("metodo_pago", "")
            
            # Validaciones
            if not cliente_id:
                mensaje = {"tipo": "error", "texto": "Seleccione un cliente"}
            elif not metodo_pago:
                mensaje = {"tipo": "error", "texto": "Seleccione método de pago"}
            elif not detalles_venta:
                mensaje = {"tipo": "error", "texto": "Agregue al menos un producto"}
            else:
                try:
                    # Usar nueva conexión para transacción
                    conn_tx = get_connection()
                    cur_tx = conn_tx.cursor()
                    
                    # Calcular total
                    total_venta = sum(item['subtotal'] for item in detalles_venta)
                    
                    # 1. INSERTAR CABECERA DE VENTA
                    cur_tx.execute("""
                        INSERT INTO ventas_cabecera (id_cliente, total, metodo_pago) 
                        VALUES (%s, %s, %s) RETURNING id_venta
                    """, (cliente_id, total_venta, metodo_pago))
                    
                    id_venta = cur_tx.fetchone()[0]
                    
                    # 2. INSERTAR DETALLES
                    for detalle in detalles_venta:
                        # Insertar detalle de venta
                        cur_tx.execute("""
                            INSERT INTO ventas_detalle (id_venta, id_producto, cantidad, precio_unitario)
                            VALUES (%s, %s, %s, %s)
                        """, (id_venta, detalle['producto_id'], detalle['cantidad'], detalle['precio_unitario']))
                        
                        # Registrar SALIDA en inventario
                        cur_tx.execute("""
                            INSERT INTO inventario (id_producto, tipo_movimiento, cantidad, referencia, observaciones)
                            VALUES (%s, 'SALIDA', %s, %s, %s)
                        """, (detalle['producto_id'], detalle['cantidad'], f'VENTA-{id_venta}', f'Venta #{id_venta}'))
                    
                    # CONFIRMAR TRANSACCIÓN
                    conn_tx.commit()
                    
                    # Mensaje de éxito
                    mensaje = {"tipo": "success", "texto": f"✅ Venta registrada exitosamente! N°: {id_venta}"}
                    
                    # Limpiar sesión
                    session.pop('detalles_venta', None)
                    detalles_venta = []
                    total_venta = 0
                    
                except Exception as e:
                    if 'conn_tx' in locals():
                        conn_tx.rollback()
                    mensaje = {"tipo": "error", "texto": f"❌ Error al registrar venta: {str(e)}"}
                finally:
                    if 'cur_tx' in locals():
                        cur_tx.close()
                    if 'conn_tx' in locals():
                        conn_tx.close()
                        
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error: {str(e)}"}

    # Obtener historial de ventas
    try:
        cur.execute("""
            SELECT vc.id_venta, TO_CHAR(vc.fecha_venta, 'DD/MM/YYYY HH24:MI') as fecha,
                   c.nombre || ' ' || c.apellido as cliente,
                   vc.total, vc.metodo_pago,
                   COUNT(vd.id_detalle) as items
            FROM ventas_cabecera vc
            LEFT JOIN clientes c ON vc.id_cliente = c.id_cliente
            LEFT JOIN ventas_detalle vd ON vc.id_venta = vd.id_venta
            GROUP BY vc.id_venta, vc.fecha_venta, c.nombre, c.apellido, vc.total, vc.metodo_pago
            ORDER BY vc.fecha_venta DESC
            LIMIT 10
        """)
        historial_ventas = cur.fetchall()
    except Exception as e:
        historial_ventas = []

    cur.close()
    conn.close()

    return render_template("ventas.html", 
                          clientes=clientes,
                          productos=productos,
                          metodos_pago=metodos_pago,
                          detalles_venta=detalles_venta,
                          total_venta=total_venta,
                          historial_ventas=historial_ventas,
                          mensaje=mensaje)


# ----------- GESTIÓN DE COMPRAS ------------
@app.route("/compras", methods=["GET", "POST"])
def compras():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None
    detalles_compra = session.get('detalles_compra', [])
    total_compra = sum(item['subtotal'] for item in detalles_compra) if detalles_compra else 0

    # Obtener proveedores para combobox
    cur.execute("SELECT id_proveedor, nombre_empresa FROM proveedores ORDER BY nombre_empresa")
    proveedores = cur.fetchall()

    # Obtener productos para combobox
    cur.execute("""
        SELECT id_producto, nombre, precio_compra 
        FROM productos 
        ORDER BY nombre
    """)
    productos = cur.fetchall()

    # AGREGAR PRODUCTO A COMPRA
    if request.method == "POST" and 'agregar_producto_compra' in request.form:
        try:
            producto_id = request.form.get("producto_id_compra", type=int)
            cantidad = request.form.get("cantidad_compra", type=int)
            precio_unitario = request.form.get("precio_unitario_compra", type=float)
            
            if producto_id and cantidad and precio_unitario:
                # Buscar el producto
                producto_info = None
                for p in productos:
                    if p[0] == producto_id:
                        producto_info = p
                        break
                
                if producto_info:
                    if cantidad <= 0:
                        mensaje = {"tipo": "error", "texto": "La cantidad debe ser mayor a cero"}
                    elif precio_unitario <= 0:
                        mensaje = {"tipo": "error", "texto": "El precio debe ser mayor a cero"}
                    else:
                        # Calcular subtotal
                        subtotal = cantidad * precio_unitario
                        
                        # Verificar si ya existe en detalles
                        producto_existente = False
                        for i, detalle in enumerate(detalles_compra):
                            if detalle['producto_id'] == producto_id:
                                # Actualizar existente
                                detalles_compra[i]['cantidad'] += cantidad
                                detalles_compra[i]['precio_unitario'] = precio_unitario
                                detalles_compra[i]['subtotal'] = detalles_compra[i]['cantidad'] * precio_unitario
                                producto_existente = True
                                mensaje = {"tipo": "success", "texto": f"Cantidad actualizada para {producto_info[1]}"}
                                break
                        
                        if not producto_existente:
                            # Agregar nuevo producto
                            detalles_compra.append({
                                'producto_id': producto_id,
                                'nombre': producto_info[1],
                                'cantidad': cantidad,
                                'precio_unitario': precio_unitario,
                                'subtotal': subtotal
                            })
                            mensaje = {"tipo": "success", "texto": f"Producto {producto_info[1]} agregado al detalle"}
                        
                        # Actualizar total y guardar en sesión
                        total_compra = sum(item['subtotal'] for item in detalles_compra)
                        session['detalles_compra'] = detalles_compra
                        
                else:
                    mensaje = {"tipo": "error", "texto": "Producto no encontrado"}
            else:
                mensaje = {"tipo": "error", "texto": "Complete todos los campos del producto"}
                
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error: {str(e)}"}

    # QUITAR PRODUCTO DE COMPRA
    elif request.method == "POST" and 'quitar_producto_compra' in request.form:
        try:
            indice = request.form.get("indice_producto_compra", type=int)
            if indice is not None and 0 <= indice < len(detalles_compra):
                producto_removido = detalles_compra.pop(indice)
                session['detalles_compra'] = detalles_compra
                total_compra = sum(item['subtotal'] for item in detalles_compra)
                mensaje = {"tipo": "success", "texto": f"Producto {producto_removido['nombre']} removido"}
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error: {str(e)}"}

    # LIMPIAR COMPRA
    elif request.method == "POST" and 'limpiar_compra' in request.form:
        session.pop('detalles_compra', None)
        detalles_compra = []
        total_compra = 0
        mensaje = {"tipo": "info", "texto": "Compra limpiada"}

    # REGISTRAR COMPRA
    elif request.method == "POST" and 'registrar_compra' in request.form:
        try:
            proveedor_id = request.form.get("proveedor_id", type=int)
            
            # Validaciones
            if not proveedor_id:
                mensaje = {"tipo": "error", "texto": "Seleccione un proveedor"}
            elif not detalles_compra:
                mensaje = {"tipo": "error", "texto": "Agregue al menos un producto"}
            else:
                try:
                    # Usar nueva conexión para transacción
                    conn_tx = get_connection()
                    cur_tx = conn_tx.cursor()
                    
                    # Calcular total
                    total_compra = sum(item['subtotal'] for item in detalles_compra)
                    
                    # 1. INSERTAR CABECERA DE COMPRA
                    try:
                        cur_tx.execute("""
                            INSERT INTO compras_cabecera (id_proveedor, total) 
                            VALUES (%s, %s) RETURNING id_compra
                        """, (proveedor_id, total_compra))
                        
                        id_compra = cur_tx.fetchone()[0]
                    except Exception as e:
                        raise e
                    
                    # 2. INSERTAR DETALLES Y REGISTRAR EN INVENTARIO
                    for detalle in detalles_compra:
                        # Insertar detalle de compra
                        cur_tx.execute("""
                            INSERT INTO compras_detalle (id_compra, id_producto, cantidad, precio_unitario)
                            VALUES (%s, %s, %s, %s)
                        """, (id_compra, detalle['producto_id'], detalle['cantidad'], detalle['precio_unitario']))
                        
                        # Registrar ENTRADA en inventario
                        cur_tx.execute("""
                            INSERT INTO inventario (id_producto, tipo_movimiento, cantidad, referencia, observaciones)
                            VALUES (%s, 'ENTRADA', %s, %s, %s)
                        """, (detalle['producto_id'], detalle['cantidad'], f'COMPRA-{id_compra}', f'Compra #{id_compra}'))
                        
                        # Actualizar precio de compra en productos
                        cur_tx.execute("""
                            UPDATE productos 
                            SET precio_compra = %s
                            WHERE id_producto = %s
                        """, (detalle['precio_unitario'], detalle['producto_id']))
                    
                    # CONFIRMAR TRANSACCIÓN
                    conn_tx.commit()
                    
                    # Mensaje de éxito
                    mensaje = {"tipo": "success", "texto": f"✅ Compra registrada exitosamente! N°: {id_compra}"}
                    
                    # Limpiar sesión
                    session.pop('detalles_compra', None)
                    detalles_compra = []
                    total_compra = 0
                    
                except Exception as e:
                    if 'conn_tx' in locals():
                        conn_tx.rollback()
                    mensaje = {"tipo": "error", "texto": f"❌ Error al registrar compra: {str(e)}"}
                finally:
                    if 'cur_tx' in locals():
                        cur_tx.close()
                    if 'conn_tx' in locals():
                        conn_tx.close()
                        
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error: {str(e)}"}

    # Obtener historial de compras
    try:
        cur.execute("""
            SELECT cc.id_compra, TO_CHAR(cc.fecha_compra, 'DD/MM/YYYY HH24:MI') as fecha,
                   p.nombre_empresa as proveedor,
                   cc.total, cc.estado,
                   COUNT(cd.id_detalle) as items
            FROM compras_cabecera cc
            LEFT JOIN proveedores p ON cc.id_proveedor = p.id_proveedor
            LEFT JOIN compras_detalle cd ON cc.id_compra = cd.id_compra
            GROUP BY cc.id_compra, cc.fecha_compra, p.nombre_empresa, cc.total, cc.estado
            ORDER BY cc.fecha_compra DESC
            LIMIT 10
        """)
        historial_compras = cur.fetchall()
    except Exception as e:
        historial_compras = []

    cur.close()
    conn.close()

    return render_template("compras.html", 
                          proveedores=proveedores,
                          productos=productos,
                          detalles_compra=detalles_compra,
                          total_compra=total_compra,
                          historial_compras=historial_compras,
                          mensaje=mensaje)


# ----------- GESTIÓN DE INVENTARIO ------------
@app.route("/inventario", methods=["GET"])
def inventario():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    # Obtener parámetros de filtro
    buscar = request.args.get('buscar', '').strip()
    proveedor_id = request.args.get('proveedor_id', type=int)
    stock_filter = request.args.get('stock', '')
    pagina = request.args.get('pagina', 1, type=int)
    limite = 10
    offset = (pagina - 1) * limite

    # Construir consulta base
    consulta_base = """
        SELECT 
            p.id_producto, 
            p.nombre, 
            p.descripcion, 
            pr.nombre_empresa,
            COALESCE(
                (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
                 FROM inventario 
                 WHERE id_producto = p.id_producto),
                0
            ) as stock_actual,
            p.precio_compra,
            p.precio_venta
        FROM productos p
        LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
        WHERE 1=1
    """
    
    parametros = []
    
    # Aplicar filtros
    if buscar:
        consulta_base += " AND (p.nombre ILIKE %s OR p.descripcion ILIKE %s)"
        parametros.extend([f'%{buscar}%', f'%{buscar}%'])
    
    if proveedor_id:
        consulta_base += " AND p.id_proveedor = %s"
        parametros.append(proveedor_id)
    
    # Filtro por stock
    if stock_filter == 'bajo':
        consulta_base += " AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) < 10 AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) > 0"
    elif stock_filter == 'agotado':
        consulta_base += " AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) = 0"
    elif stock_filter == 'disponible':
        consulta_base += " AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) > 0"

    # Consulta para contar total
    consulta_contar = "SELECT COUNT(*) FROM productos p WHERE 1=1"
    contar_parametros = []
    
    if buscar:
        consulta_contar += " AND (p.nombre ILIKE %s OR p.descripcion ILIKE %s)"
        contar_parametros.extend([f'%{buscar}%', f'%{buscar}%'])
    
    if proveedor_id:
        consulta_contar += " AND p.id_proveedor = %s"
        contar_parametros.append(proveedor_id)
    
    # Ejecutar consulta de conteo
    if contar_parametros:
        cur.execute(consulta_contar, tuple(contar_parametros))
    else:
        cur.execute(consulta_contar)
    
    total_productos = cur.fetchone()[0]
    
    # Consulta principal con ordenamiento y paginación
    consulta_final = consulta_base + " ORDER BY p.nombre LIMIT %s OFFSET %s"
    parametros.extend([limite, offset])
    
    if parametros:
        cur.execute(consulta_final, tuple(parametros))
    else:
        cur.execute(consulta_final, (limite, offset))
    
    inventario_lista = cur.fetchall()

    # Calcular estadísticas
    valor_total_inventario = 0
    productos_stock_bajo = 0
    productos_agotados = 0
    
    for item in inventario_lista:
        stock = item[4]  # stock_actual
        precio_compra = item[5]  # precio_compra
        
        # Calcular valor en inventario
        valor_total_inventario += stock * precio_compra
        
        # Contar productos con stock bajo
        if 0 < stock < 10:
            productos_stock_bajo += 1
        
        # Contar productos agotados
        if stock == 0:
            productos_agotados += 1

    # Obtener proveedores para filtro
    cur.execute("SELECT id_proveedor, nombre_empresa FROM proveedores ORDER BY nombre_empresa")
    proveedores = cur.fetchall()

    # Calcular páginas
    paginas = (total_productos + limite - 1) // limite

    # Obtener últimos movimientos
    try:
        cur.execute("""
            SELECT 
                i.fecha_movimiento,
                p.nombre,
                i.tipo_movimiento,
                i.cantidad,
                i.referencia
            FROM inventario i
            LEFT JOIN productos p ON i.id_producto = p.id_producto
            ORDER BY i.fecha_movimiento DESC
            LIMIT 10
        """)
        movimientos = cur.fetchall()
    except Exception as e:
        movimientos = []

    cur.close()
    conn.close()

    return render_template("inventario.html",
                         inventario=inventario_lista,
                         proveedores=proveedores,
                         valor_total_inventario=valor_total_inventario,
                         productos_stock_bajo=productos_stock_bajo,
                         productos_agotados=productos_agotados,
                         total_productos=total_productos,
                         paginas=paginas,
                         pagina_actual=pagina,
                         movimientos=movimientos)


# ----------- GESTIÓN DE REPORTES ------------
@app.route("/reportes", methods=["GET", "POST"])
def reportes():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None
    datos_reporte = None
    tipo_reporte = request.args.get('tipo', 'ventas')
    fecha_inicio = request.args.get('fecha_inicio', '')
    fecha_fin = request.args.get('fecha_fin', '')
    mes = request.args.get('mes', datetime.now().strftime('%Y-%m'))

    if request.method == "GET" and (tipo_reporte or fecha_inicio or fecha_fin or mes):
        try:
            if tipo_reporte == 'ventas':
                # Reporte de ventas por período
                if fecha_inicio and fecha_fin:
                    cur.execute("""
                        SELECT DATE(vc.fecha_venta) as fecha, 
                               COUNT(*) as total_ventas,
                               SUM(vc.total) as monto_total,
                               AVG(vc.total) as promedio_venta
                        FROM ventas_cabecera vc
                        WHERE vc.fecha_venta BETWEEN %s AND %s
                        GROUP BY DATE(vc.fecha_venta)
                        ORDER BY fecha
                    """, (fecha_inicio, fecha_fin))
                else:
                    # Ventas del mes actual
                    cur.execute("""
                        SELECT DATE(vc.fecha_venta) as fecha, 
                               COUNT(*) as total_ventas,
                               SUM(vc.total) as monto_total,
                               AVG(vc.total) as promedio_venta
                        FROM ventas_cabecera vc
                        WHERE DATE_TRUNC('month', vc.fecha_venta) = DATE_TRUNC('month', CURRENT_DATE)
                        GROUP BY DATE(vc.fecha_venta)
                        ORDER BY fecha
                    """)
                
            elif tipo_reporte == 'productos_mas_vendidos':
                # Productos más vendidos
                cur.execute("""
                    SELECT p.nombre, 
                           SUM(vd.cantidad) as total_vendido,
                           SUM(vd.cantidad * vd.precio_unitario) as monto_total,
                           pr.nombre_empresa
                    FROM ventas_detalle vd
                    JOIN productos p ON vd.id_producto = p.id_producto
                    LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
                    JOIN ventas_cabecera vc ON vd.id_venta = vc.id_venta
                    WHERE DATE_TRUNC('month', vc.fecha_venta) = DATE_TRUNC('month', CURRENT_DATE)
                    GROUP BY p.id_producto, p.nombre, pr.nombre_empresa
                    ORDER BY total_vendido DESC
                    LIMIT 10
                """)
                
            elif tipo_reporte == 'clientes':
                # Clientes que más compran
                cur.execute("""
                    SELECT c.nombre || ' ' || c.apellido as cliente,
                           COUNT(vc.id_venta) as total_compras,
                           SUM(vc.total) as monto_total,
                           MAX(vc.fecha_venta) as ultima_compra
                    FROM clientes c
                    JOIN ventas_cabecera vc ON c.id_cliente = vc.id_cliente
                    WHERE vc.fecha_venta >= CURRENT_DATE - INTERVAL '30 days'
                    GROUP BY c.id_cliente, c.nombre, c.apellido
                    ORDER BY monto_total DESC
                    LIMIT 10
                """)
                
            elif tipo_reporte == 'stock':
                # Reporte de stock
                cur.execute("""
                    SELECT p.nombre,
                           COALESCE(SUM(CASE WHEN i.tipo_movimiento = 'ENTRADA' THEN i.cantidad ELSE -i.cantidad END), 0) as stock_actual,
                           p.precio_compra,
                           p.precio_venta,
                           (COALESCE(SUM(CASE WHEN i.tipo_movimiento = 'ENTRADA' THEN i.cantidad ELSE -i.cantidad END), 0) * p.precio_compra) as valor_inventario
                    FROM productos p
                    LEFT JOIN inventario i ON p.id_producto = i.id_producto
                    GROUP BY p.id_producto, p.nombre, p.precio_compra, p.precio_venta
                    HAVING COALESCE(SUM(CASE WHEN i.tipo_movimiento = 'ENTRADA' THEN i.cantidad ELSE -i.cantidad END), 0) < 10
                    ORDER BY stock_actual
                """)
                
            datos_reporte = cur.fetchall()
            
        except Exception as e:
            mensaje = {"tipo": "error", "texto": f"Error al generar reporte: {str(e)}"}
            datos_reporte = []

    # Obtener estadísticas generales para el dashboard
    try:
        # Ventas del mes actual
        cur.execute("""
            SELECT SUM(total) as ventas_mes_actual,
                   COUNT(*) as total_ventas_mes,
                   AVG(total) as promedio_venta_mes
            FROM ventas_cabecera
            WHERE DATE_TRUNC('month', fecha_venta) = DATE_TRUNC('month', CURRENT_DATE)
        """)
        stats_ventas = cur.fetchone() or [0, 0, 0]
        
        # Compras del mes actual
        cur.execute("""
            SELECT SUM(total) as compras_mes_actual
            FROM compras_cabecera
            WHERE DATE_TRUNC('month', fecha_compra) = DATE_TRUNC('month', CURRENT_DATE)
        """)
        stats_compras = cur.fetchone() or [0]
        
        # Productos con stock bajo
        cur.execute("""
            SELECT COUNT(*) as productos_bajo_stock
            FROM productos p
            LEFT JOIN (
                SELECT id_producto, 
                       SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) as stock
                FROM inventario
                GROUP BY id_producto
            ) i ON p.id_producto = i.id_producto
            WHERE COALESCE(i.stock, 0) < 10
        """)
        stats_stock = cur.fetchone() or [0]
        
    except Exception as e:
        stats_ventas = [0, 0, 0]
        stats_compras = [0]
        stats_stock = [0]

    cur.close()
    conn.close()

    return render_template("reportes.html",
                         tipo_reporte=tipo_reporte,
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin,
                         mes=mes,
                         datos_reporte=datos_reporte,
                         mensaje=mensaje,
                         stats_ventas=stats_ventas,
                         stats_compras=stats_compras,
                         stats_stock=stats_stock,
                         datetime=datetime)


# ----------- CONFIGURACIÓN ------------
@app.route("/configuracion", methods=["GET", "POST"])
def configuracion():
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()

    mensaje = None

    if request.method == "POST":
        accion = request.form.get("accion")
        
        if accion == "actualizar_empresa":
            nombre_empresa = request.form.get("nombre_empresa", "").strip()
            telefono = request.form.get("telefono", "").strip()
            correo = request.form.get("correo", "").strip()
            direccion = request.form.get("direccion", "").strip()
            ruc = request.form.get("ruc", "").strip()
            
            try:
                # Verificar si ya existe configuración
                cur.execute("SELECT COUNT(*) FROM configuracion WHERE clave = 'empresa_nombre'")
                if cur.fetchone()[0] > 0:
                    # Actualizar configuración existente
                    configuraciones = [
                        ('empresa_nombre', nombre_empresa),
                        ('empresa_telefono', telefono),
                        ('empresa_correo', correo),
                        ('empresa_direccion', direccion),
                        ('empresa_ruc', ruc)
                    ]
                    
                    for clave, valor in configuraciones:
                        cur.execute("""
                            UPDATE configuracion 
                            SET valor = %s, fecha_actualizacion = CURRENT_TIMESTAMP
                            WHERE clave = %s
                        """, (valor, clave))
                else:
                    # Insertar nueva configuración
                    configuraciones = [
                        ('empresa_nombre', nombre_empresa),
                        ('empresa_telefono', telefono),
                        ('empresa_correo', correo),
                        ('empresa_direccion', direccion),
                        ('empresa_ruc', ruc)
                    ]
                    
                    for clave, valor in configuraciones:
                        cur.execute("""
                            INSERT INTO configuracion (clave, valor)
                            VALUES (%s, %s)
                        """, (clave, valor))
                
                conn.commit()
                mensaje = {"tipo": "success", "texto": "✅ Configuración de empresa actualizada correctamente"}
                
            except Exception as e:
                mensaje = {"tipo": "error", "texto": f"❌ Error al actualizar configuración: {str(e)}"}
        
        elif accion == "actualizar_sistema":
            # Aquí puedes agregar más configuraciones del sistema
            impuesto_iva = request.form.get("impuesto_iva", "12.00")
            moneda = request.form.get("moneda", "USD")
            formato_fecha = request.form.get("formato_fecha", "DD/MM/YYYY")
            
            try:
                configuraciones = [
                    ('impuesto_iva', impuesto_iva),
                    ('moneda', moneda),
                    ('formato_fecha', formato_fecha)
                ]
                
                for clave, valor in configuraciones:
                    cur.execute("""
                        INSERT INTO configuracion (clave, valor)
                        VALUES (%s, %s)
                        ON CONFLICT (clave) DO UPDATE SET
                        valor = EXCLUDED.valor,
                        fecha_actualizacion = CURRENT_TIMESTAMP
                    """, (clave, valor))
                
                conn.commit()
                mensaje = {"tipo": "success", "texto": "✅ Configuración del sistema actualizada"}
                
            except Exception as e:
                mensaje = {"tipo": "error", "texto": f"❌ Error: {str(e)}"}

    # Obtener configuración actual
    configuracion_actual = {}
    try:
        cur.execute("SELECT clave, valor FROM configuracion")
        for clave, valor in cur.fetchall():
            configuracion_actual[clave] = valor
    except Exception as e:
        # Si la tabla no existe, crear valores por defecto
        configuracion_actual = {
            'empresa_nombre': 'Mi Empresa',
            'empresa_telefono': '',
            'empresa_correo': '',
            'empresa_direccion': '',
            'empresa_ruc': '',
            'impuesto_iva': '12.00',
            'moneda': 'USD',
            'formato_fecha': 'DD/MM/YYYY'
        }

    cur.close()
    conn.close()

    return render_template("configuracion.html",
                         configuracion=configuracion_actual,
                         mensaje=mensaje)


# ----------- API PARA INVENTARIO ------------
@app.route("/api/inventario/<int:id>/movimientos", methods=["GET"])
def api_movimientos_producto(id):
    """API para obtener movimientos de un producto"""
    if "usuario" not in session:
        return jsonify({"error": "No autorizado"}), 401

    conn = get_connection()
    cur = conn.cursor()
    
    try:
        # Obtener movimientos del producto
        cur.execute("""
            SELECT 
                TO_CHAR(i.fecha_movimiento, 'DD/MM/YYYY HH24:MI') as fecha_movimiento,
                i.tipo_movimiento,
                i.cantidad,
                i.referencia,
                i.observaciones
            FROM inventario i
            WHERE i.id_producto = %s
            ORDER BY i.fecha_movimiento DESC
            LIMIT 50
        """, (id,))
        
        movimientos = []
        for row in cur.fetchall():
            movimientos.append({
                "fecha_movimiento": row[0],
                "tipo_movimiento": row[1],
                "cantidad": row[2],
                "referencia": row[3],
                "observaciones": row[4]
            })
        
        # Obtener stock actual
        cur.execute("""
            SELECT COALESCE(
                (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
                 FROM inventario 
                 WHERE id_producto = %s),
                0
            ) as stock_actual
        """, (id,))
        
        stock_actual = cur.fetchone()[0]
        
        return jsonify({
            "id_producto": id,
            "stock_actual": stock_actual,
            "movimientos": movimientos,
            "total_movimientos": len(movimientos)
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/api/inventario/movimientos", methods=["GET"])
def api_todos_movimientos():
    """API para obtener todos los movimientos"""
    if "usuario" not in session:
        return jsonify({"error": "No autorizado"}), 401

    conn = get_connection()
    cur = conn.cursor()
    
    try:
        # Obtener todos los movimientos
        cur.execute("""
            SELECT 
                TO_CHAR(i.fecha_movimiento, 'DD/MM/YYYY HH24:MI') as fecha_movimiento,
                p.nombre as nombre_producto,
                i.tipo_movimiento,
                i.cantidad,
                i.referencia,
                i.observaciones
            FROM inventario i
            LEFT JOIN productos p ON i.id_producto = p.id_producto
            ORDER BY i.fecha_movimiento DESC
            LIMIT 100
        """)
        
        movimientos = []
        for row in cur.fetchall():
            movimientos.append({
                "fecha_movimiento": row[0],
                "nombre_producto": row[1],
                "tipo_movimiento": row[2],
                "cantidad": row[3],
                "referencia": row[4],
                "observaciones": row[5]
            })
        
        return jsonify({
            "movimientos": movimientos,
            "total_movimientos": len(movimientos)
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


# ----------- FUNCIONALIDAD DE AJUSTE DE STOCK ------------
@app.route("/inventario", methods=["POST"])
def ajuste_stock():
    """Manejar ajuste de stock desde inventario.html"""
    if "usuario" not in session:
        return redirect(url_for("login"))

    if request.method == "POST" and request.form.get("accion") == "ajustar_stock":
        conn = get_connection()
        cur = conn.cursor()
        
        try:
            producto_id = request.form.get("producto_id")
            tipo_movimiento = request.form.get("tipo_movimiento")
            cantidad = int(request.form.get("cantidad"))
            motivo = request.form.get("motivo", "")
            observaciones = request.form.get("observaciones", "")
            
            # Validar cantidad
            if cantidad <= 0:
                return redirect(url_for("inventario", mensaje={"tipo": "error", "texto": "La cantidad debe ser mayor a cero"}))
            
            # Obtener nombre del producto
            cur.execute("SELECT nombre FROM productos WHERE id_producto = %s", (producto_id,))
            producto_nombre = cur.fetchone()[0]
            
            # Crear referencia
            referencia = f"AJUSTE-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
            
            # Registrar movimiento en inventario
            cur.execute("""
                INSERT INTO inventario (id_producto, tipo_movimiento, cantidad, referencia, observaciones)
                VALUES (%s, %s, %s, %s, %s)
            """, (producto_id, tipo_movimiento, cantidad, referencia, observaciones))
            
            conn.commit()
            
            # Mensaje de éxito
            nuevo_stock = obtener_stock_actual(cur, producto_id)
            mensaje = {
                "tipo": "success",
                "texto": f"✅ Stock ajustado para {producto_nombre}\nTipo: {tipo_movimiento}\nCantidad: {cantidad}\nNuevo stock: {nuevo_stock}"
            }
            
            return redirect(url_for("inventario", mensaje=mensaje))
            
        except Exception as e:
            conn.rollback()
            return redirect(url_for("inventario", mensaje={"tipo": "error", "texto": f"❌ Error al ajustar stock: {str(e)}"}))
        finally:
            cur.close()
            conn.close()

def obtener_stock_actual(cur, producto_id):
    """Función auxiliar para obtener stock actual"""
    cur.execute("""
        SELECT COALESCE(
            (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
             FROM inventario 
             WHERE id_producto = %s),
            0
        ) as stock_actual
    """, (producto_id,))
    return cur.fetchone()[0]


# ----------- RUTAS PARA AJAX ------------
@app.route("/api/productos/<int:id>/stock", methods=["GET"])
def api_stock_producto(id):
    """API para obtener stock de un producto"""
    if "usuario" not in session:
        return jsonify({"error": "No autorizado"}), 401

    conn = get_connection()
    cur = conn.cursor()
    
    try:
        cur.execute("""
            SELECT COALESCE(
                (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
                 FROM inventario 
                 WHERE id_producto = %s),
                0
            ) as stock_actual
        """, (id,))
        
        stock = cur.fetchone()[0]
        
        return jsonify({
            "id_producto": id,
            "stock_actual": stock,
            "disponible": stock > 0
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


@app.route("/api/ventas/hoy", methods=["GET"])
def api_ventas_hoy():
    """API para obtener ventas del día"""
    if "usuario" not in session:
        return jsonify({"error": "No autorizado"}), 401

    conn = get_connection()
    cur = conn.cursor()
    
    try:
        cur.execute("""
            SELECT COUNT(*) as total_ventas,
                   SUM(total) as monto_total
            FROM ventas_cabecera
            WHERE DATE(fecha_venta) = CURRENT_DATE
        """)
        
        result = cur.fetchone()
        total_ventas = result[0] or 0
        monto_total = result[1] or 0
        
        return jsonify({
            "fecha": datetime.now().strftime('%Y-%m-%d'),
            "total_ventas": total_ventas,
            "monto_total": float(monto_total)
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/reportes/pdf")
def exportar_reportes_pdf():
    if "usuario" not in session:
        return redirect(url_for("login"))

    tipo_reporte = request.args.get("tipo", "ventas")
    fecha_inicio = request.args.get("fecha_inicio", "")
    fecha_fin = request.args.get("fecha_fin", "")
    usuario = session.get("usuario", "Usuario")

    conn = get_connection()
    cur = conn.cursor()

    datos = []
    titulo = "Reporte de Ventas"
    cabeceras = ["Fecha", "N° Ventas", "Total Ventas", "Promedio por Venta"]
    totales = {}

    # ================= CONSULTA =================
    query = """
        SELECT DATE(vc.fecha_venta),
               COUNT(*),
               SUM(vc.total),
               ROUND(AVG(vc.total), 2)
        FROM ventas_cabecera vc
    """
    params = []
    where = []

    if fecha_inicio:
        where.append("DATE(vc.fecha_venta) >= %s")
        params.append(fecha_inicio)
    if fecha_fin:
        where.append("DATE(vc.fecha_venta) <= %s")
        params.append(fecha_fin)

    if where:
        query += " WHERE " + " AND ".join(where)

    query += " GROUP BY DATE(vc.fecha_venta) ORDER BY 1"
    cur.execute(query, params)
    datos = cur.fetchall()

    if datos:
        total_ventas = sum(r[2] for r in datos)
        total_cantidad = sum(r[1] for r in datos)
        totales = {
            "total_ventas": total_ventas,
            "total_cantidad": total_cantidad,
            "promedio_general": round(total_ventas / total_cantidad, 2) if total_cantidad else 0
        }

    cur.close()
    conn.close()

    # ================= PDF =================
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # TÍTULO
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 10, safe_text(titulo), ln=True, align="C")
    pdf.ln(5)

    # INFO
    pdf.set_font("Arial", "", 10)
    pdf.cell(0, 8, safe_text(f"Fecha de generación: {datetime.now().strftime('%d/%m/%Y %H:%M')}"), ln=True)
    pdf.cell(0, 8, safe_text(f"Generado por: {usuario}"), ln=True)

    if fecha_inicio or fecha_fin:
        pdf.cell(
            0, 8,
            safe_text(f"Desde: {fecha_inicio}  Hasta: {fecha_fin}"),
            ln=True
        )

    pdf.ln(5)

    # RESUMEN
    if totales:
        pdf.set_font("Arial", "B", 11)
        pdf.cell(0, 8, "Resumen Estadístico", ln=True)
        pdf.set_font("Arial", "", 10)
        pdf.cell(0, 6, safe_text(f"Total de ventas: {totales['total_cantidad']}"), ln=True)
        pdf.cell(0, 6, safe_text(f"Monto total: ${totales['total_ventas']:,.2f}"), ln=True)
        pdf.cell(0, 6, safe_text(f"Promedio por venta: ${totales['promedio_general']:,.2f}"), ln=True)
        pdf.ln(8)

    # TABLA
    if datos:
        ancho_cols = [35, 30, 40, 40]

        pdf.set_font("Arial", "B", 10)
        pdf.set_fill_color(220, 220, 220)

        for i, cab in enumerate(cabeceras):
            pdf.cell(ancho_cols[i], 8, safe_text(cab), 1, 0, "C", True)
        pdf.ln()

        pdf.set_font("Arial", "", 9)
        fill = False

        for fila in datos:
            pdf.set_fill_color(245, 245, 245 if fill else 255)

            for i, valor in enumerate(fila):
                if isinstance(valor, (int, float)):
                    texto = f"${valor:,.2f}" if isinstance(valor, float) else f"{valor}"
                    align = "R"
                else:
                    texto = safe_text(valor)
                    align = "L"

                pdf.cell(ancho_cols[i], 6, safe_text(texto), 1, 0, align, fill)

            pdf.ln()
            fill = not fill
    else:
        pdf.set_font("Arial", "I", 11)
        pdf.cell(0, 10, safe_text("No hay datos para mostrar."), ln=True, align="C")

    # PIE
    pdf.ln(10)
    pdf.set_font("Arial", "I", 8)
    pdf.cell(0, 5, safe_text("Sistema de Gestión Empresarial - Reporte automático"), ln=True, align="C")

    # ================= RESPONSE =================
    pdf_bytes = pdf.output(dest="S").encode("latin-1")

    nombre_archivo = f"Reporte_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"

    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f'attachment; filename="{nombre_archivo}"'
    return response

    


# ----------- EXPORTAR INVENTARIO A CSV ------------
@app.route("/exportar/inventario/csv")
def exportar_inventario_csv():
    """Exportar inventario a CSV"""
    if "usuario" not in session:
        return redirect(url_for("login"))

    conn = get_connection()
    cur = conn.cursor()
    
    try:
        # Obtener datos (misma consulta que PDF)
        buscar = request.args.get('buscar', '').strip()
        proveedor_id = request.args.get('proveedor_id', type=int)
        stock_filter = request.args.get('stock', '')
        
        consulta_base = """
            SELECT 
                p.id_producto, 
                p.nombre, 
                p.descripcion,
                pr.nombre_empresa,
                COALESCE(
                    (SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) 
                     FROM inventario 
                     WHERE id_producto = p.id_producto),
                    0
                ) as stock_actual,
                p.precio_compra,
                p.precio_venta
            FROM productos p
            LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
            WHERE 1=1
        """
        
        parametros = []
        
        if buscar:
            consulta_base += " AND (p.nombre ILIKE %s OR p.descripcion ILIKE %s)"
            parametros.extend([f'%{buscar}%', f'%{buscar}%'])
        
        if proveedor_id:
            consulta_base += " AND p.id_proveedor = %s"
            parametros.append(proveedor_id)
        
        if stock_filter == 'bajo':
            consulta_base += " AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) < 10 AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) > 0"
        elif stock_filter == 'agotado':
            consulta_base += " AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) = 0"
        elif stock_filter == 'disponible':
            consulta_base += " AND COALESCE((SELECT SUM(CASE WHEN tipo_movimiento = 'ENTRADA' THEN cantidad ELSE -cantidad END) FROM inventario WHERE id_producto = p.id_producto), 0) > 0"
        
        consulta_base += " ORDER BY p.nombre"
        
        if parametros:
            cur.execute(consulta_base, tuple(parametros))
        else:
            cur.execute(consulta_base)
        
        inventario = cur.fetchall()
        
        # Crear CSV en memoria
        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_NONNUMERIC)
        
        # Encabezados
        writer.writerow([
            'ID', 'Producto', 'Descripción', 'Proveedor', 'Stock Actual', 
            'Precio Compra', 'Precio Venta', 'Valor en Inventario', 'Estado'
        ])
        
        # Datos
        for item in inventario:
            stock = item[4]
            valor = stock * item[5]
            
            if stock == 0:
                estado = "AGOTADO"
            elif stock < 10:
                estado = "BAJO STOCK"
            else:
                estado = "NORMAL"
            
            writer.writerow([
                item[0], item[1], item[2] or '', item[3] or '', stock,
                f"{item[5]:.2f}", f"{item[6]:.2f}", f"{valor:.2f}", estado
            ])
        
        # Calcular totales
        valor_total = sum(item[4] * item[5] for item in inventario)
        writer.writerow([])
        writer.writerow(['TOTALES:', '', '', '', '', '', '', f"{valor_total:.2f}", ''])
        
        # Devolver CSV
        fecha = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"inventario_{fecha}.csv"
        
        response = make_response(output.getvalue())
        response.headers.set('Content-Type', 'text/csv')
        response.headers.set('Content-Disposition', f'attachment; filename="{filename}"')
        
        return response
        
    except Exception as e:
        return f"Error al generar CSV: {str(e)}", 500
    finally:
        cur.close()
        conn.close()


# ----------- FUNCIONES DE UTILIDAD ------------
def verificar_tablas():
    """Verificar y crear tablas si no existen"""
    conn = get_connection()
    cur = conn.cursor()
    
    try:
        # Verificar tabla de configuración
        cur.execute("""
            CREATE TABLE IF NOT EXISTS configuracion (
                id_config SERIAL PRIMARY KEY,
                clave VARCHAR(100) UNIQUE NOT NULL,
                valor TEXT,
                fecha_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        print("✅ Tablas verificadas/creadas correctamente")
        
    except Exception as e:
        print(f"❌ Error al verificar tablas: {str(e)}")
    finally:
        cur.close()
        conn.close()


# ----------- DECORATOR PARA INICIALIZACIÓN ------------
@app.before_request
def inicializar_aplicacion():
    """Ejecutar al iniciar la aplicación (solo primera vez)"""
    if not hasattr(app, 'inicializado'):
        print("🚀 Inicializando aplicación...")
        verificar_tablas()
        app.inicializado = True
        print("✅ Aplicación lista")

    


# -------- Cargar usuario para editar --------

@app.route("/editar/<int:id>")
def editar(id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT usuario, clave FROM usuarios WHERE id=%s", (id,))
    user = cur.fetchone()
    cur.close()
    conn.close()

    return render_template("registro.html", editar_id=id, usuario=user[0], clave=user[1])


# ---------- Guardar edición ----------

@app.route("/actualizar", methods=["POST"])
def actualizar():
    id = request.form["id"]
    usuario = request.form["usuario"]
    clave = request.form["clave"]

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE usuarios SET usuario=%s, clave=%s WHERE id=%s",
                (usuario, clave, id))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("registro"))


# ----------- Eliminar usuario -----------

@app.route("/eliminar/<int:id>")
def eliminar(id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM usuarios WHERE id=%s", (id,))
    conn.commit()
    cur.close()
    conn.close()

    return redirect(url_for("registro"))


# ----------- Cerrar sesión -----------

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ------------ MAIN ------------
if __name__ == "__main__":
    print("🚀 Servidor iniciando...")
    print("🌐 Accede en: http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
    