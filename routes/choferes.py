from flask import Blueprint, render_template, request, redirect, url_for, flash
from utils.db import get_db_connection
from utils.decorators import requiere_sesion, requiere_permiso

choferes_bp = Blueprint('choferes', __name__, url_prefix='/choferes')


@choferes_bp.route('/')
@requiere_sesion()
@requiere_permiso('ver_choferes')
def choferes():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT ch.id, ch.nombre_completo, ch.activo, ch.id_sucursal, s.nombre AS sucursal
            FROM choferes ch
            LEFT JOIN sucursales s ON ch.id_sucursal = s.id
            ORDER BY ch.activo DESC, ch.nombre_completo
        """)
        choferes = cursor.fetchall()

        cursor.execute("SELECT id, nombre FROM sucursales WHERE activo = 1 ORDER BY nombre")
        sucursales = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return render_template('choferes/choferes.html', choferes=choferes, sucursales=sucursales)


@choferes_bp.route('/nuevo', methods=['POST'])
@requiere_sesion()
@requiere_permiso('crear_chofer')
def nuevo_chofer():
    nombre_completo = request.form['nombre_completo'].strip()
    id_sucursal = request.form['id_sucursal']

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO choferes (nombre_completo, id_sucursal, activo) VALUES (%s, %s, 1)",
            (nombre_completo, id_sucursal)
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    flash('Chofer registrado correctamente.', 'success')
    return redirect(url_for('choferes.choferes'))


@choferes_bp.route('/editar/<int:id>', methods=['POST'])
@requiere_sesion()
@requiere_permiso('editar_chofer')
def editar_chofer(id):
    nombre_completo = request.form['nombre_completo'].strip()
    id_sucursal = request.form['id_sucursal']

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE choferes SET nombre_completo=%s, id_sucursal=%s WHERE id=%s",
            (nombre_completo, id_sucursal, id)
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    flash('Chofer actualizado correctamente.', 'success')
    return redirect(url_for('choferes.choferes'))


@choferes_bp.route('/baja/<int:id>')
@requiere_sesion()
@requiere_permiso('baja_chofer')
def baja_chofer(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE choferes SET activo = 0 WHERE id = %s", (id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    flash('Chofer dado de baja.', 'warning')
    return redirect(url_for('choferes.choferes'))


@choferes_bp.route('/alta/<int:id>')
@requiere_sesion()
@requiere_permiso('alta_chofer')
def alta_chofer(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE choferes SET activo = 1 WHERE id = %s", (id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    flash('Chofer reactivado.', 'success')
    return redirect(url_for('choferes.choferes'))
