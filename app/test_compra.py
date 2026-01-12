# test_compras.py
from database import get_connection

def test_compra():
    conn = get_connection()
    cur = conn.cursor()
    
    print("=== VERIFICANDO COMPRAS ===")
    
    # 1. Verificar proveedores
    print("\n1. Proveedores disponibles:")
    cur.execute("SELECT id_proveedor, nombre_empresa FROM proveedores LIMIT 5")
    proveedores = cur.fetchall()
    for p in proveedores:
        print(f"  ID: {p[0]}, Empresa: {p[1]}")
    
    # 2. Verificar productos
    print("\n2. Productos disponibles:")
    cur.execute("SELECT id_producto, nombre, precio_compra FROM productos LIMIT 5")
    productos = cur.fetchall()
    for p in productos:
        print(f"  ID: {p[0]}, Nombre: {p[1]}, Precio compra: ${p[2]}")
    
    # 3. Insertar compra de prueba
    print("\n3. Insertando compra de prueba...")
    if proveedores and productos:
        try:
            # Insertar cabecera
            cur.execute("""
                INSERT INTO compras_cabecera (id_proveedor, total) 
                VALUES (%s, %s) RETURNING id_compra
            """, (proveedores[0][0], 500.00))
            
            id_compra = cur.fetchone()[0]
            print(f"  Compra creada ID: {id_compra}")
            
            # Insertar detalle
            cur.execute("""
                INSERT INTO compras_detalle (id_compra, id_producto, cantidad, precio_unitario)
                VALUES (%s, %s, %s, %s)
            """, (id_compra, productos[0][0], 10, productos[0][2]))
            
            # Registrar en inventario
            cur.execute("""
                INSERT INTO inventario (id_producto, tipo_movimiento, cantidad, referencia, observaciones)
                VALUES (%s, 'ENTRADA', %s, %s, %s)
            """, (productos[0][0], 10, f'COMPRA-{id_compra}', 'Compra de prueba'))
            
            conn.commit()
            print("  ✅ Compra de prueba insertada exitosamente!")
            
            # Verificar que se insertó
            cur.execute("SELECT * FROM compras_cabecera WHERE id_compra = %s", (id_compra,))
            compra = cur.fetchone()
            print(f"  Compra verificada: ID {compra[0]}, Total: ${compra[3]}")
            
        except Exception as e:
            conn.rollback()
            print(f"  ❌ Error: {str(e)}")
    
    cur.close()
    conn.close()

if __name__ == "__main__":
    test_compra()