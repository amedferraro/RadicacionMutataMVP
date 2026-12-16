from django.contrib.auth.models import AbstractUser
from django.db import models


class Dependencia(models.Model):
    nombre = models.CharField(max_length=150, verbose_name='Nombre')
    codigo = models.CharField(max_length=50, unique=True, verbose_name='Código')
    activa = models.BooleanField(default=True, verbose_name='Activa')

    class Meta:
        verbose_name = 'Dependencia'
        verbose_name_plural = 'Dependencias'
        ordering = ['nombre']

    def __str__(self):
        return f"{self.nombre} ({self.codigo})"


class Usuario(AbstractUser):
    cargo = models.CharField(max_length=150, blank=True, verbose_name='Cargo')
    dependencia = models.ForeignKey(
        Dependencia,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='usuarios',
        verbose_name='Dependencia'
    )

    class Meta:
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def __str__(self):
        return f"{self.get_full_name() or self.username} - {self.cargo or 'Sin cargo'}"


class TipoDocumento(models.Model):
    TIPO_CHOICES = [
        ('CIN', 'Comunicación Interna'),
        ('CEX', 'Comunicación Externa'),
        ('DEC', 'Decreto'),
        ('RES', 'Resolución'),
        ('CIR', 'Circular'),
    ]

    prefijo = models.CharField(max_length=10, unique=True, choices=TIPO_CHOICES, verbose_name='Prefijo')
    nombre = models.CharField(max_length=150, verbose_name='Nombre')
    dias_habiles_plazo = models.PositiveIntegerField(default=15, verbose_name='Días Hábiles de Plazo')

    class Meta:
        verbose_name = 'Tipo de Documento'
        verbose_name_plural = 'Tipos de Documentos'
        ordering = ['nombre']

    def __str__(self):
        return f"[{self.prefijo}] {self.nombre} ({self.dias_habiles_plazo} días)"


class SecuenciaConsecutivo(models.Model):
    prefijo = models.CharField(max_length=10, verbose_name='Prefijo')
    fecha_aaaammdd = models.CharField(max_length=8, verbose_name='Fecha AAAAMMDD')
    ultimo_numero = models.PositiveIntegerField(default=0, verbose_name='Último Número')

    class Meta:
        verbose_name = 'Secuencia de Consecutivo'
        verbose_name_plural = 'Secuencias de Consecutivos'
        constraints = [
            models.UniqueConstraint(
                fields=['prefijo', 'fecha_aaaammdd'],
                name='unique_prefijo_fecha_consecutivo'
            )
        ]

    def __str__(self):
        return f"{self.prefijo}-{self.fecha_aaaammdd}: {self.ultimo_numero}"


class Radicado(models.Model):
    ESTADO_CHOICES = [
        ('RADICADO', 'Radicado'),
        ('EN_TRAMITE', 'En Trámite'),
        ('RESPONDIDO', 'Respondido'),
        ('ANULADO', 'Anulado'),
    ]

    numero_radicado = models.CharField(max_length=30, unique=True, verbose_name='Número de Radicado')
    tipo_documento = models.ForeignKey(
        TipoDocumento,
        on_delete=models.PROTECT,
        related_name='radicados',
        verbose_name='Tipo de Documento'
    )
    dependencia_destino = models.ForeignKey(
        Dependencia,
        on_delete=models.PROTECT,
        related_name='radicados_destino',
        verbose_name='Dependencia Destino'
    )
    remitente = models.CharField(max_length=255, verbose_name='Remitente')
    asunto = models.TextField(verbose_name='Asunto')
    fecha_radicacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Radicación')
    fecha_limite_respuesta = models.DateField(null=True, blank=True, verbose_name='Fecha Límite de Respuesta')
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='RADICADO',
        verbose_name='Estado'
    )
    usuario_radicador = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name='radicados_creados',
        verbose_name='Usuario Radicador'
    )

    class Meta:
        verbose_name = 'Radicado'
        verbose_name_plural = 'Radicados'
        ordering = ['-fecha_radicacion']

    def __str__(self):
        return f"{self.numero_radicado} - {self.asunto[:50]}"


class HistorialMovimiento(models.Model):
    radicado = models.ForeignKey(
        Radicado,
        on_delete=models.PROTECT,
        related_name='movimientos',
        verbose_name='Radicado'
    )
    estado_anterior = models.CharField(max_length=20, blank=True, verbose_name='Estado Anterior')
    estado_nuevo = models.CharField(max_length=20, verbose_name='Estado Nuevo')
    dependencia_origen = models.ForeignKey(
        Dependencia,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='movimientos_salida',
        verbose_name='Dependencia Origen'
    )
    dependencia_destino = models.ForeignKey(
        Dependencia,
        on_delete=models.PROTECT,
        related_name='movimientos_entrada',
        verbose_name='Dependencia Destino'
    )
    observacion = models.TextField(verbose_name='Observación')
    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name='movimientos_realizados',
        verbose_name='Usuario'
    )
    fecha_movimiento = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Movimiento')

    class Meta:
        verbose_name = 'Historial de Movimiento'
        verbose_name_plural = 'Historiales de Movimientos'
        ordering = ['-fecha_movimiento']

    def __str__(self):
        return f"Movimiento {self.radicado.numero_radicado} ({self.estado_anterior} -> {self.estado_nuevo})"


class AnulacionJustificada(models.Model):
    radicado = models.OneToOneField(
        Radicado,
        on_delete=models.PROTECT,
        related_name='anulacion',
        verbose_name='Radicado'
    )
    motivo = models.TextField(verbose_name='Motivo')
    usuario_autoriza = models.ForeignKey(
        Usuario,
        on_delete=models.PROTECT,
        related_name='anulaciones_autorizadas',
        verbose_name='Usuario Autoriza'
    )
    fecha_anulacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Anulación')

    class Meta:
        verbose_name = 'Anulación Justificada'
        verbose_name_plural = 'Anulaciones Justificadas'
        ordering = ['-fecha_anulacion']

    def __str__(self):
        return f"Anulación de {self.radicado.numero_radicado}"


class DiaFestivo(models.Model):
    fecha = models.DateField(unique=True, verbose_name='Fecha')
    descripcion = models.CharField(max_length=150, verbose_name='Descripción')

    class Meta:
        verbose_name = 'Día Festivo'
        verbose_name_plural = 'Días Festivos'
        ordering = ['fecha']

    def __str__(self):
        return f"{self.fecha} - {self.descripcion}"
