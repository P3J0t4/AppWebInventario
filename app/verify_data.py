# verify_data.py
from database import get_connection

def verify_data():
    conn = get_connection()
    cur = conn.cursor()
    
    print("=" * 50)
    print("VERIFICACIÓN DE DATOS PARA VENTAS")
    print("=" * 50)
    
    # 1. Clientes
    cur.execute("SELECT id_cliente, nombre, apellido FROM clientes")
    clientes = cur.fetchall()
    print(f"\n1. CLIENTES ({len(clientes)}):")
    if clientes:
        for c in clientes:
            print(f"   ID: {c[0]}, Nombre: {c[1]} {c[2]}")
    else:
        print("   ❌ NO HAY CLIENTES - Agrega al menos uno")
        return False
    
    # 2. Productos
    cur.execute("""
        SELECT p.id_producto, p.nombre, p.precio_venta 
        FROM productos p
    """)
    productos = cur.fetchall()
    print(f"\n2. PRODUCTOS ({len(productos)}):")
    if productos:
        for p in productos[:5]:  # Mostrar primeros 5
            print(f"   ID: {p[0]}, Nombre: {p[1]}, Precio: ${p[2]}")
        if len(productos) > 5:
            print(f"   ... y {len(productos) - 5} más")
    else:
        print("   ❌ NO HAY PRODUCTOS - Agrega al menos uno")
        return False
    
    # 3. Inventario (opcional)
    try:
        cur.execute("SELECT COUNT(*) FROM inventario")
        inventario_count = cur.fetchone()[0]
        print(f"\n3. INVENTARIO: {inventario_count} movimientos")
    except:
        print("\n3. INVENTARIO: Tabla no existe o tiene error")
    
    # 4. Tablas necesarias
    print("\n4. TABLAS EXISTENTES:")
    cur.execute("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public'
        AND table_name IN ('ventas_cabecera', 'ventas_detalle', 'inventario')
    """)
    tablas = cur.fetchall()
    tablas_nombres = [t[0] for t in tablas]
    
    required = ['ventas_cabecera', 'ventas_detalle', 'inventario']
    for tabla in required:
        if tabla in tablas_nombres:
            print(f"   ✅ {tabla}")
        else:
            print(f"   ❌ {tabla} - FALTA")
    
    cur.close()
    conn.close()
    
    print("\n" + "=" * 50)
    print("VERIFICACIÓN COMPLETADA")
    print("=" * 50)
    
    return len(clientes) > 0 and len(productos) > 0

if __name__ == "__main__":
    verify_data()