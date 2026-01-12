# test_venta_directa.py
from database import get_connection
import sys

def test_venta_directa():
    print("=" * 60)
    print("PRUEBA DIRECTA DE VENTA EN BASE DE DATOS")
    print("=" * 60)
    
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        
        # 1. Verificar cliente
        cur.execute("SELECT id_cliente FROM clientes LIMIT 1")
        cliente = cur.fetchone()
        if not cliente:
            print("❌ Error: No hay clientes en la base de datos")
            print("   Ejecuta: INSERT INTO clientes (nombre, apellido) VALUES ('Cliente', 'Prueba')")
            return False
        
        cliente_id = cliente[0]
        print(f"✅ Cliente encontrado ID: {cliente_id}")
        
        # 2. Verificar producto
        cur.execute("SELECT id_producto, precio_venta FROM productos LIMIT 1")
        producto = cur.fetchone()
        if not producto:
            print("❌ Error: No hay productos en la base de datos")
            print("   Ejecuta: INSERT INTO productos (nombre, precio_compra, precio_venta) VALUES ('Producto Prueba', 10, 20)")
            return False
        
        producto_id = producto[0]
        precio = producto[1]
        print(f"✅ Producto encontrado ID: {producto_id}, Precio: ${precio}")
        
        # 3. Intentar registrar venta
        print("\nIntentando registrar venta...")
        
        try:
            # Iniciar transacción con BEGIN explícito
            cur.execute("BEGIN")
            
            # Insertar cabecera
            cur.execute("""
                INSERT INTO ventas_cabecera (id_cliente, total, metodo_pago) 
                VALUES (%s, %s, %s) RETURNING id_venta
            """, (cliente_id, 100.00, 'EFECTIVO'))
            
            id_venta = cur.fetchone()[0]
            print(f"✅ Venta cabecera creada ID: {id_venta}")
            
            # Insertar detalle
            cur.execute("""
                INSERT INTO ventas_detalle (id_venta, id_producto, cantidad, precio_unitario)
                VALUES (%s, %s, %s, %s)
            """, (id_venta, producto_id, 2, precio))
            print("✅ Detalle de venta insertado")
            
            # Registrar en inventario
            try:
                cur.execute("""
                    INSERT INTO inventario (id_producto, tipo_movimiento, cantidad, referencia, observaciones)
                    VALUES (%s, 'SALIDA', %s, %s, %s)
                """, (producto_id, 2, f'VENTA-{id_venta}', 'Venta de prueba'))
                print("✅ Registro en inventario")
            except Exception as inv_error:
                print(f"⚠️ Error en inventario (continuando): {str(inv_error)}")
            
            # Commit
            conn.commit()
            print("\n" + "=" * 60)
            print("✅ ¡PRUEBA EXITOSA!")
            print(f"   Venta registrada con ID: {id_venta}")
            print("=" * 60)
            
            # Verificar
            cur.execute("SELECT * FROM ventas_cabecera WHERE id_venta = %s", (id_venta,))
            venta = cur.fetchone()
            print(f"\nVenta verificada:")
            print(f"  ID: {venta[0]}")
            print(f"  Cliente: {venta[1]}")
            print(f"  Total: ${venta[3]}")
            print(f"  Método: {venta[4]}")
            
            return True
            
        except Exception as e:
            # Rollback explícito
            cur.execute("ROLLBACK")
            print(f"❌ Error en transacción: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
            
    except Exception as e:
        print(f"❌ Error de conexión: {str(e)}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    success = test_venta_directa()
    sys.exit(0 if success else 1)