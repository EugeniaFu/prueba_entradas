from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify, current_app
from argon2 import PasswordHasher
from utils.db import get_db_connection
import secrets
from datetime import timedelta
from flask_mail import Message
from utils.datetime_utils import get_local_now, get_local_now_naive

login_bp = Blueprint('login', __name__, url_prefix='/login')
ph = PasswordHasher()

@login_bp.route('/check_email')
def check_email():
    email = request.args.get('email')
    exists = False
    if email:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute('SELECT id FROM usuarios WHERE correo=%s', (email,))
            user = cursor.fetchone()
        finally:
            cursor.close()
            conn.close()
        if user:
            exists = True
    return jsonify({'exists': exists})

@login_bp.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        login_ok = False
        requiere_cambio = False
        try:
            cursor.execute('SELECT * FROM usuarios WHERE correo=%s', (username,))
            user = cursor.fetchone()
            if user:
                try:
                    if ph.verify(user['password_hash'], password):
                        session['user_id'] = user['id']
                        session['rol_id'] = user['rol_id']
                        session['sucursal_id'] = user['sucursal_id']

                        # Permisos por rol
                        cursor.execute("""
                            SELECT p.nombre
                            FROM permisos p
                            JOIN roles_permisos rp ON p.id = rp.permiso_id
                            WHERE rp.rol_id = %s AND rp.permitido = 1
                        """, (user['rol_id'],))
                        permisos_rol = {row['nombre'] for row in cursor.fetchall()}

                        # Permisos desactivados individualmente
                        cursor.execute("""
                            SELECT p.nombre
                            FROM permisos p
                            JOIN usuarios_permisos up ON p.id = up.permiso_id
                            WHERE up.usuario_id = %s AND up.permitido = 0
                        """, (user['id'],))
                        permisos_desactivados = {row['nombre'] for row in cursor.fetchall()}

                        # Permisos activados individualmente (opcional, si manejas excepciones positivas)
                        cursor.execute("""
                            SELECT p.nombre
                            FROM permisos p
                            JOIN usuarios_permisos up ON p.id = up.permiso_id
                            WHERE up.usuario_id = %s AND up.permitido = 1
                        """, (user['id'],))
                        permisos_activados = {row['nombre'] for row in cursor.fetchall()}

                        # Permisos finales: (rol + activados) - desactivados
                        permisos = list((permisos_rol | permisos_activados) - permisos_desactivados)
                        session['permisos'] = permisos

                        login_ok = True
                        requiere_cambio = user.get('requiere_cambio_password', False)
                except Exception:
                    pass
        finally:
            cursor.close()
            conn.close()

        if login_ok:
            if requiere_cambio:
                return redirect(url_for('usuarios.perfil'))
            else:
                return redirect(url_for('dashboard.dashboard'))

        flash('Contraseña incorrecta', 'danger')
        return render_template('login/login.html')
    return render_template('login/login.html')


@login_bp.route('/recover', methods=['GET', 'POST'])
def recover():
    if request.method == 'POST':
        email = request.form['email']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, nombre FROM usuarios WHERE correo=%s", (email,))
            user = cursor.fetchone()
            if user:
                # Generar token seguro y fecha de expiración
                token = secrets.token_urlsafe(32)
                expires_at = get_local_now_naive() + timedelta(hours=1)
                cursor2 = conn.cursor()
                try:
                    cursor2.execute(
                        "INSERT INTO password_reset_tokens (usuario_id, token, expires_at) VALUES (%s, %s, %s)",
                        (user['id'], token, expires_at)
                    )
                    conn.commit()
                finally:
                    cursor2.close()
                # Enviar correo con el enlace
                reset_url = url_for('login.reset_password', token=token, _external=True)

                # Usar logo público si está configurado en las variables de entorno
                # Para configurar: agregar PUBLIC_LOGO_URL=https://tudominio.com/logo.png en .env
                logo_url = current_app.config.get('PUBLIC_LOGO_URL')

                html_body = render_template(
                    'login/email.html',
                    nombre=user['nombre'],
                    reset_url=reset_url,
                    year=get_local_now().year,
                    logo_url=logo_url
                )
                msg = Message(
                    subject="Recupera tu contraseña - Andamios Colosio",
                    recipients=[email],
                    html=html_body
                )

                try:
                    mail = current_app.extensions['mail']
                    mail.send(msg)
                    flash('Si el correo está registrado, recibirás un mensaje con instrucciones para restablecer tu contraseña.', 'info')
                except Exception as e:
                    # Log del error para el administrador
                    current_app.logger.error(f"Error al enviar correo de recuperación: {str(e)}")

                    # Solo mostrar enlace si está permitido en la configuración (desarrollo)
                    if current_app.config.get('SHOW_RESET_LINKS_ON_ERROR', False):
                        flash(f'⚠️ MODO DESARROLLO: Error al enviar correo. <br><strong>Enlace temporal:</strong> <a href="{reset_url}" target="_blank" class="alert-link">Restablecer contraseña</a>', 'warning')
                    else:
                        # En producción o cuando esté deshabilitado: nunca mostrar el enlace
                        flash('Error temporal en el servicio de correo electrónico. Inténtalo más tarde o contacta al administrador.', 'danger')
            else:
                flash('Si el correo está registrado, recibirás un mensaje con instrucciones para restablecer tu contraseña.', 'info')
        finally:
            cursor.close()
            conn.close()
        return redirect(url_for('login.login'))
    return render_template('login/recover.html')

@login_bp.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT t.id, t.usuario_id, t.expires_at, t.usado, u.correo
            FROM password_reset_tokens t
            JOIN usuarios u ON t.usuario_id = u.id
            WHERE t.token=%s
        """, (token,))
        token_data = cursor.fetchone()
        if not token_data or token_data['usado'] or get_local_now_naive() > token_data['expires_at']:
            flash('El enlace de recuperación es inválido o ha expirado.', 'danger')
            return redirect(url_for('login.recover'))

        if request.method == 'POST':
            nueva = request.form['nueva_contraseña']
            confirmar = request.form['confirmar_contraseña']
            import re
            if nueva != confirmar:
                flash('Las contraseñas no coinciden.', 'danger')
            elif len(nueva) < 8 or not re.search(r'[A-Z]', nueva) or not re.search(r'\d', nueva) or not re.search(r'[!@#$%^&*()_+\-=\[\]{};\'\\|,.<>\/?]', nueva):
                flash('La contraseña debe tener al menos 8 caracteres, una mayúscula, un número y un carácter especial.', 'danger')
            else:
                ph_local = PasswordHasher()
                password_hash = ph_local.hash(nueva)
                cursor2 = conn.cursor()
                try:
                    cursor2.execute("UPDATE usuarios SET password_hash=%s, requiere_cambio_password=FALSE WHERE id=%s", (password_hash, token_data['usuario_id']))
                    cursor2.execute("UPDATE password_reset_tokens SET usado=TRUE WHERE id=%s", (token_data['id'],))
                    conn.commit()
                finally:
                    cursor2.close()
                flash('Contraseña restablecida correctamente. Ahora puedes iniciar sesión.', 'success')
                return redirect(url_for('login.login'))
    finally:
        cursor.close()
        conn.close()
    return render_template('login/reset_password.html')
