"""
Capa de servicios y reglas de negocio críticas para la Ventanilla Única
de Correspondencia — Alcaldía de Mutatá.

Cumplimiento normativo:
- Ley 594 de 2000 y Acuerdo AGN 060 de 2001 (inmutabilidad, consecutivos, trazabilidad)
- Ley 1755 de 2015 (términos en días hábiles y semaforización de alertas)
"""

from datetime import date, datetime, timedelta
import time
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone

from ventanilla.models import (
    AnulacionJustificada,
    DiaFestivo,
    HistorialMovimiento,
    Radicado,
    SecuenciaConsecutivo,
)

BOGOTA_TZ = ZoneInfo('America/Bogota')
MAX_REINTENTOS_CONCURRENCIA = 3
ESTADOS_VALIDOS = {codigo for codigo, _ in Radicado.ESTADO_CHOICES}


def _obtener_fecha_bogota() -> date:
    """Retorna la fecha actual en zona horaria de Colombia (America/Bogota)."""
    return timezone.localtime(timezone.now(), BOGOTA_TZ).date()


def _normalizar_a_fecha(valor) -> date:
    """Convierte un datetime (aware o naive) o date a un objeto datetime.date."""
    if isinstance(valor, datetime):
        if timezone.is_aware(valor):
            return timezone.localtime(valor, BOGOTA_TZ).date()
        return valor.date()
    return valor


def calcular_fecha_limite(fecha_inicio, dias_habiles: int):
    """
    Calcula la fecha límite sumando `dias_habiles` estrictamente en días
    laborables de Colombia (excluyendo sábados, domingos y registros de DiaFestivo).

    Si `dias_habiles` es None o <= 0, retorna None (documento sin plazo legal).
    """
    if dias_habiles is None or dias_habiles <= 0:
        return None

    fecha_actual = _normalizar_a_fecha(fecha_inicio)
    festivos = set(
        DiaFestivo.objects.filter(fecha__gt=fecha_actual).values_list('fecha', flat=True)
    )

    dias_sumados = 0
    while dias_sumados < dias_habiles:
        fecha_actual += timedelta(days=1)
        if fecha_actual.weekday() < 5 and fecha_actual not in festivos:
            dias_sumados += 1

    return fecha_actual


def calcular_dias_habiles_restantes(fecha_limite, fecha_referencia=None):
    """
    Calcula la cantidad de días hábiles entre `fecha_referencia` (por defecto hoy
    en America/Bogota) y `fecha_limite`.

    Retorna:
    - None si `fecha_limite` es None.
    - Entero positivo si aún quedan días hábiles antes del vencimiento.
    - 0 si la fecha límite es hoy.
    - Entero negativo si la fecha límite ya venció (en mora).
    """
    if fecha_limite is None:
        return None

    limite = _normalizar_a_fecha(fecha_limite)
    referencia = (
        _obtener_fecha_bogota()
        if fecha_referencia is None
        else _normalizar_a_fecha(fecha_referencia)
    )

    if limite == referencia:
        return 0

    if limite > referencia:
        festivos = set(
            DiaFestivo.objects.filter(
                fecha__gt=referencia,
                fecha__lte=limite,
            ).values_list('fecha', flat=True)
        )
        dias = 0
        cursor = referencia
        while cursor < limite:
            cursor += timedelta(days=1)
            if cursor.weekday() < 5 and cursor not in festivos:
                dias += 1
        return dias

    # Caso vencido (limite < referencia)
    festivos = set(
        DiaFestivo.objects.filter(
            fecha__gt=limite,
            fecha__lte=referencia,
        ).values_list('fecha', flat=True)
    )
    dias_mora = 0
    cursor = limite
    while cursor < referencia:
        cursor += timedelta(days=1)
        if cursor.weekday() < 5 and cursor not in festivos:
            dias_mora += 1

    # Si ya pasó la fecha límite en fin de semana/festivo (0 días hábiles transcurridos),
    # igualmente está vencido y se marca con -1 para reflejar mora.
    return -dias_mora if dias_mora > 0 else -1


def obtener_semaforo(radicado: Radicado) -> dict:
    """
    Evalúa el estado del semáforo legal (Ley 1755 de 2015) para un radicado.

    Retorna un diccionario con las claves:
    - color: 'gris' | 'azul' | 'verde' | 'naranja' | 'rojo'
    - etiqueta: texto descriptivo del estado
    - dias_restantes: int o None
    """
    if radicado.estado in ('RESPONDIDO', 'ANULADO'):
        return {
            'color': 'gris',
            'etiqueta': radicado.get_estado_display(),
            'dias_restantes': None,
        }

    if radicado.fecha_limite_respuesta is None:
        return {
            'color': 'azul',
            'etiqueta': 'Sin plazo legal',
            'dias_restantes': None,
        }

    dias_restantes = calcular_dias_habiles_restantes(radicado.fecha_limite_respuesta)

    if dias_restantes > 3:
        return {
            'color': 'verde',
            'etiqueta': 'En tiempo',
            'dias_restantes': dias_restantes,
        }
    if dias_restantes >= 0:
        return {
            'color': 'naranja',
            'etiqueta': 'Próximo a vencer',
            'dias_restantes': dias_restantes,
        }
    return {
        'color': 'rojo',
        'etiqueta': 'En mora',
        'dias_restantes': dias_restantes,
    }


def crear_radicado_atomico(
    usuario,
    tipo_documento,
    dependencia_destino,
    remitente: str,
    asunto: str,
) -> Radicado:
    """
    Crea un nuevo radicado de forma atómica, garantizando consecutivo único diario
    sin saltos ni colisiones bajo concurrencia (plan de contingencia Riesgo R1).

    Valida campos obligatorios (CA-NOR-02), genera número oficial
    `PREFIJO + AAAAMMDD + 0001`, calcula fecha límite hábil y crea el registro
    inicial en HistorialMovimiento.
    """
    errores = {}
    if usuario is None:
        errores['usuario'] = 'El usuario radicador es obligatorio.'
    if tipo_documento is None:
        errores['tipo_documento'] = 'El tipo de documento es obligatorio.'
    if dependencia_destino is None:
        errores['dependencia_destino'] = 'La dependencia destino es obligatoria.'

    remitente_limpio = remitente.strip() if isinstance(remitente, str) else ''
    if not remitente_limpio:
        errores['remitente'] = 'El remitente es obligatorio y no puede estar vacío.'

    asunto_limpio = asunto.strip() if isinstance(asunto, str) else ''
    if not asunto_limpio:
        errores['asunto'] = 'El asunto es obligatorio y no puede estar vacío.'

    if errores:
        raise ValidationError(errores)

    prefijo = tipo_documento.prefijo

    for intento in range(1, MAX_REINTENTOS_CONCURRENCIA + 1):
        try:
            with transaction.atomic():
                fecha_hoy = _obtener_fecha_bogota()
                fecha_aaaammdd = fecha_hoy.strftime('%Y%m%d')

                # Creación segura de la secuencia ante concurrencia inicial (savepoint)
                try:
                    with transaction.atomic():
                        SecuenciaConsecutivo.objects.get_or_create(
                            prefijo=prefijo,
                            fecha_aaaammdd=fecha_aaaammdd,
                            defaults={'ultimo_numero': 0},
                        )
                except IntegrityError:
                    # Otro hilo/proceso creó la secuencia al mismo tiempo; se continúa al bloqueo
                    pass

                secuencia = SecuenciaConsecutivo.objects.select_for_update().get(
                    prefijo=prefijo,
                    fecha_aaaammdd=fecha_aaaammdd,
                )
                secuencia.ultimo_numero += 1
                secuencia.save(update_fields=['ultimo_numero'])

                numero_radicado = f'{prefijo}{fecha_aaaammdd}{secuencia.ultimo_numero:04d}'
                fecha_limite = calcular_fecha_limite(
                    fecha_hoy,
                    tipo_documento.dias_habiles_plazo,
                )

                radicado = Radicado.objects.create(
                    numero_radicado=numero_radicado,
                    tipo_documento=tipo_documento,
                    dependencia_destino=dependencia_destino,
                    remitente=remitente_limpio,
                    asunto=asunto_limpio,
                    fecha_limite_respuesta=fecha_limite,
                    estado='RADICADO',
                    usuario_radicador=usuario,
                )

                HistorialMovimiento.objects.create(
                    radicado=radicado,
                    estado_anterior='',
                    estado_nuevo='RADICADO',
                    dependencia_origen=None,
                    dependencia_destino=dependencia_destino,
                    observacion='Radicación inicial en ventanilla.',
                    usuario=usuario,
                )

                return radicado
        except OperationalError:
            if intento == MAX_REINTENTOS_CONCURRENCIA:
                raise
            time.sleep(0.05 * intento)


def registrar_movimiento(
    radicado: Radicado,
    usuario,
    nuevo_estado: str,
    nueva_dependencia,
    observacion: str,
) -> HistorialMovimiento:
    """
    Registra un cambio de estado y/o traslado de dependencia de un radicado de
    forma atómica e inmutable en el historial.

    Impide modificar radicados en estado ANULADO y exige observación no vacía.
    """
    if radicado is None:
        raise ValidationError('El radicado es obligatorio.')
    if usuario is None:
        raise ValidationError('El usuario que registra el movimiento es obligatorio.')
    if nueva_dependencia is None:
        raise ValidationError('La nueva dependencia destino es obligatoria.')

    observacion_limpia = observacion.strip() if isinstance(observacion, str) else ''
    if not observacion_limpia:
        raise ValidationError('La observación del movimiento es obligatoria.')

    if nuevo_estado not in ESTADOS_VALIDOS:
        raise ValidationError(f'Estado no válido: {nuevo_estado}.')

    if nuevo_estado == 'ANULADO':
        raise ValidationError(
            'Para anular un radicado debe utilizar el proceso de anulación justificada.'
        )

    with transaction.atomic():
        radicado_actual = Radicado.objects.select_for_update().get(pk=radicado.pk)

        if radicado_actual.estado == 'ANULADO':
            raise ValidationError(
                'No se puede modificar ni registrar movimientos sobre un radicado en estado ANULADO.'
            )

        estado_anterior = radicado_actual.estado
        dependencia_origen = radicado_actual.dependencia_destino

        radicado_actual.estado = nuevo_estado
        radicado_actual.dependencia_destino = nueva_dependencia
        radicado_actual.save(update_fields=['estado', 'dependencia_destino'])

        movimiento = HistorialMovimiento.objects.create(
            radicado=radicado_actual,
            estado_anterior=estado_anterior,
            estado_nuevo=nuevo_estado,
            dependencia_origen=dependencia_origen,
            dependencia_destino=nueva_dependencia,
            observacion=observacion_limpia,
            usuario=usuario,
        )

        # Mantener sincronizada la instancia recibida por el llamador
        radicado.estado = radicado_actual.estado
        radicado.dependencia_destino = radicado_actual.dependencia_destino

        return movimiento


def anular_radicado(radicado: Radicado, usuario, motivo: str) -> AnulacionJustificada:
    """
    Anula un radicado mediante acto justificado sin eliminarlo físicamente
    (cumplimiento Ley 594 / AGN 060).

    Impide anular dos veces el mismo radicado y exige un motivo no vacío.
    """
    if radicado is None:
        raise ValidationError('El radicado es obligatorio.')
    if usuario is None:
        raise ValidationError('El usuario que autoriza la anulación es obligatorio.')

    motivo_limpio = motivo.strip() if isinstance(motivo, str) else ''
    if not motivo_limpio:
        raise ValidationError('El motivo de anulación es obligatorio y no puede estar vacío.')

    with transaction.atomic():
        radicado_actual = Radicado.objects.select_for_update().get(pk=radicado.pk)

        if (
            radicado_actual.estado == 'ANULADO'
            or AnulacionJustificada.objects.filter(radicado=radicado_actual).exists()
        ):
            raise ValidationError(
                f'El radicado {radicado_actual.numero_radicado} ya se encuentra anulado.'
            )

        estado_anterior = radicado_actual.estado
        dependencia_actual = radicado_actual.dependencia_destino

        anulacion = AnulacionJustificada.objects.create(
            radicado=radicado_actual,
            motivo=motivo_limpio,
            usuario_autoriza=usuario,
        )

        radicado_actual.estado = 'ANULADO'
        radicado_actual.save(update_fields=['estado'])

        HistorialMovimiento.objects.create(
            radicado=radicado_actual,
            estado_anterior=estado_anterior,
            estado_nuevo='ANULADO',
            dependencia_origen=dependencia_actual,
            dependencia_destino=dependencia_actual,
            observacion=f'Anulación justificada: {motivo_limpio}',
            usuario=usuario,
        )

        # Mantener sincronizada la instancia recibida por el llamador
        radicado.estado = radicado_actual.estado

        return anulacion
