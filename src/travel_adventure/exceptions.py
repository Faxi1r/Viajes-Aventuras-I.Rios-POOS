"""Errores que se muestran sin exponer SQL, claves ni trazas técnicas."""


class AppError(Exception):
    """Error esperado que el menú puede mostrar al usuario."""


class ConfigError(AppError):
    """Falta una configuración o tiene un valor incorrecto."""


class ValidationError(AppError):
    """El dato ingresado no cumple las reglas."""


class AuthenticationError(AppError):
    """El correo o la contraseña no coinciden."""


class AccountLockedError(AppError):
    """La cuenta quedó bloqueada por intentos fallidos."""


class PermissionDeniedError(AppError):
    """No hay sesión o el rol no permite esta operación."""


class NotFoundError(AppError):
    """No se encontró el registro solicitado."""


class BusinessRuleError(AppError):
    """La operación no cumple una regla del negocio."""


class DatabaseError(AppError):
    """Error de base de datos; el detalle queda en el log."""


class IntegrityViolation(DatabaseError):
    """La base rechazó un dato por una restricción."""


class FormCancelled(Exception):
    """Se usa cuando el usuario ingresa 0 para cancelar un formulario."""
