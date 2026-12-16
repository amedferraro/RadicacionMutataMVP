from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    Dependencia,
    Usuario,
    TipoDocumento,
    SecuenciaConsecutivo,
    Radicado,
    HistorialMovimiento,
    AnulacionJustificada,
    DiaFestivo,
)


@admin.register(Dependencia)
class DependenciaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'codigo', 'activa')
    search_fields = ('nombre', 'codigo')
    list_filter = ('activa',)


@admin.register(Usuario)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Información Institucional', {'fields': ('cargo', 'dependencia')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Información Institucional', {'fields': ('cargo', 'dependencia')}),
    )
    list_display = ('username', 'email', 'first_name', 'last_name', 'cargo', 'dependencia', 'is_staff')
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'dependencia')


@admin.register(TipoDocumento)
class TipoDocumentoAdmin(admin.ModelAdmin):
    list_display = ('prefijo', 'nombre', 'dias_habiles_plazo')
    search_fields = ('prefijo', 'nombre')


@admin.register(SecuenciaConsecutivo)
class SecuenciaConsecutivoAdmin(admin.ModelAdmin):
    list_display = ('prefijo', 'fecha_aaaammdd', 'ultimo_numero')
    search_fields = ('prefijo', 'fecha_aaaammdd')
    list_filter = ('prefijo',)


@admin.register(Radicado)
class RadicadoAdmin(admin.ModelAdmin):
    list_display = (
        'numero_radicado',
        'tipo_documento',
        'dependencia_destino',
        'remitente',
        'estado',
        'fecha_radicacion',
        'fecha_limite_respuesta',
        'usuario_radicador',
    )
    search_fields = ('numero_radicado', 'remitente', 'asunto')
    list_filter = ('estado', 'tipo_documento', 'dependencia_destino', 'fecha_radicacion')
    readonly_fields = ('numero_radicado', 'fecha_radicacion', 'usuario_radicador')

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions


@admin.register(HistorialMovimiento)
class HistorialMovimientoAdmin(admin.ModelAdmin):
    list_display = (
        'radicado',
        'estado_anterior',
        'estado_nuevo',
        'dependencia_origen',
        'dependencia_destino',
        'usuario',
        'fecha_movimiento',
    )
    search_fields = ('radicado__numero_radicado', 'observacion')
    list_filter = ('estado_nuevo', 'dependencia_destino', 'fecha_movimiento')
    readonly_fields = (
        'radicado',
        'estado_anterior',
        'estado_nuevo',
        'dependencia_origen',
        'dependencia_destino',
        'observacion',
        'usuario',
        'fecha_movimiento',
    )

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions


@admin.register(AnulacionJustificada)
class AnulacionJustificadaAdmin(admin.ModelAdmin):
    list_display = ('radicado', 'usuario_autoriza', 'fecha_anulacion')
    search_fields = ('radicado__numero_radicado', 'motivo')
    readonly_fields = ('radicado', 'motivo', 'usuario_autoriza', 'fecha_anulacion')

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions


@admin.register(DiaFestivo)
class DiaFestivoAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'descripcion')
    search_fields = ('descripcion', 'fecha')
    list_filter = ('fecha',)
