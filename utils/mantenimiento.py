import os

NOMBRE_ARCHIVO_BANDERA = 'MANTENIMIENTO.on'


def ruta_bandera(app):
    return os.path.join(app.root_path, NOMBRE_ARCHIVO_BANDERA)


def mantenimiento_activo(app):
    return os.path.exists(ruta_bandera(app))
