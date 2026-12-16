from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from ventanilla.forms import AnulacionForm, MovimientoForm, RadicacionForm
from ventanilla.models import (
    AnulacionJustificada,
    Dependencia,
    Radicado,
    TipoDocumento,
)
from ventanilla.services import (
    anular_radicado,
    crear_radicado_atomico,
    obtener_semaforo,
    registrar_movimiento,
)

PRIORIDAD_SEMAFORO = {
    'rojo': 0,
    'naranja': 1,
    'verde': 2,
    'azul': 3,
    'gris': 4,
}


def _formatear_error_validacion(exc: ValidationError) -> str:
    """Convierte una ValidationError de Django en un mensaje legible."""
    if hasattr(exc, 'message_dict'):
        partes = []
        for errores in exc.message_dict.values():
            partes.extend(errores)
        return ' '.join(partes)
    return ' '.join(exc.messages)


def inicio(request):
    if request.user.is_authenticated:
        return redirect('tablero')
    return redirect('login')


def health(request):
    return JsonResponse({
        'sistema': 'Ventanilla Única de Correspondencia',
        'entidad': 'Alcaldía Municipal de Mutatá',
        'estado': 'Operativo',
    })


@login_required
def radicar(request):
    if request.method == 'POST':
        form = RadicacionForm(request.POST)
        if form.is_valid():
            try:
                radicado = crear_radicado_atomico(
                    usuario=request.user,
                    tipo_documento=form.cleaned_data['tipo_documento'],
                    dependencia_destino=form.cleaned_data['dependencia_destino'],
                    remitente=form.cleaned_data['remitente'],
                    asunto=form.cleaned_data['asunto'],
                )
            except ValidationError as exc:
                messages.error(request, _formatear_error_validacion(exc))
            else:
                messages.success(
                    request,
                    f'Radicado {radicado.numero_radicado} generado exitosamente.',
                )
                return redirect('constancia', numero_radicado=radicado.numero_radicado)
        else:
            messages.error(
                request,
                'Verifique los campos obligatorios del formulario de radicación.',
            )
    else:
        form = RadicacionForm()

    tipos_plazos = {
        str(td.pk): {
            'prefijo': td.prefijo,
            'nombre': td.nombre,
            'dias_habiles': td.dias_habiles_plazo,
        }
        for td in TipoDocumento.objects.all().order_by('nombre')
    }

    return render(
        request,
        'ventanilla/radicar.html',
        {
            'form': form,
            'tipos_plazos': tipos_plazos,
        },
    )


@login_required
def constancia(request, numero_radicado):
    radicado = get_object_or_404(
        Radicado.objects.select_related(
            'tipo_documento',
            'dependencia_destino',
            'usuario_radicador',
        ),
        numero_radicado=numero_radicado,
    )
    semaforo = obtener_semaforo(radicado)
    return render(
        request,
        'ventanilla/constancia.html',
        {
            'radicado': radicado,
            'semaforo': semaforo,
        },
    )


@login_required
def tablero(request):
    # KPIs reales sobre el universo de radicados activos
    activos_qs = Radicado.objects.filter(
        estado__in=['RADICADO', 'EN_TRAMITE']
    ).only('id', 'estado', 'fecha_limite_respuesta')

    kpis = {
        'total_activos': 0,
        'verde': 0,
        'naranja': 0,
        'rojo': 0,
    }
    for rad in activos_qs:
        kpis['total_activos'] += 1
        sem = obtener_semaforo(rad)
        if sem['color'] in ('verde', 'naranja', 'rojo'):
            kpis[sem['color']] += 1

    # Filtros GET
    filtro_q = (request.GET.get('q') or '').strip()
    filtro_dependencia = (request.GET.get('dependencia') or '').strip()
    filtro_estado = (request.GET.get('estado') or '').strip()

    radicados_qs = Radicado.objects.select_related(
        'tipo_documento',
        'dependencia_destino',
        'usuario_radicador',
    )

    if filtro_q:
        radicados_qs = radicados_qs.filter(
            Q(numero_radicado__icontains=filtro_q)
            | Q(remitente__icontains=filtro_q)
            | Q(asunto__icontains=filtro_q)
        )

    if filtro_dependencia.isdigit():
        radicados_qs = radicados_qs.filter(dependencia_destino_id=int(filtro_dependencia))

    estados_validos = {codigo for codigo, _ in Radicado.ESTADO_CHOICES}
    if filtro_estado in estados_validos:
        radicados_qs = radicados_qs.filter(estado=filtro_estado)

    filas = []
    for radicado in radicados_qs:
        semaforo = obtener_semaforo(radicado)
        dias = semaforo['dias_restantes']
        filas.append({
            'radicado': radicado,
            'semaforo': semaforo,
            'dias_abs': abs(dias) if dias is not None else None,
        })

    # Ordenar por urgencia normativa (vencidos -> próximos a vencer -> en tiempo -> sin plazo -> cerrados)
    filas.sort(
        key=lambda item: (
            PRIORIDAD_SEMAFORO.get(item['semaforo']['color'], 9),
            item['semaforo']['dias_restantes']
            if item['semaforo']['dias_restantes'] is not None
            else 999999,
            -item['radicado'].fecha_radicacion.timestamp(),
        )
    )

    dependencias = Dependencia.objects.filter(activa=True).order_by('nombre')

    return render(
        request,
        'ventanilla/tablero.html',
        {
            'kpis': kpis,
            'filas': filas,
            'dependencias': dependencias,
            'estados': Radicado.ESTADO_CHOICES,
            'filtro_q': filtro_q,
            'filtro_dependencia': filtro_dependencia,
            'filtro_estado': filtro_estado,
            'hay_filtros': bool(filtro_q or filtro_dependencia or filtro_estado),
        },
    )


@login_required
def expediente(request, numero_radicado):
    radicado = get_object_or_404(
        Radicado.objects.select_related(
            'tipo_documento',
            'dependencia_destino',
            'usuario_radicador',
        ),
        numero_radicado=numero_radicado,
    )

    estado_inicial_mov = (
        radicado.estado
        if radicado.estado in ('EN_TRAMITE', 'RESPONDIDO')
        else 'EN_TRAMITE'
    )
    movimiento_form = MovimientoForm(
        initial={
            'nuevo_estado': estado_inicial_mov,
            'nueva_dependencia': radicado.dependencia_destino_id,
        }
    )
    anulacion_form = AnulacionForm()

    if request.method == 'POST':
        accion = request.POST.get('accion')

        if accion == 'movimiento':
            movimiento_form = MovimientoForm(request.POST)
            if movimiento_form.is_valid():
                try:
                    registrar_movimiento(
                        radicado=radicado,
                        usuario=request.user,
                        nuevo_estado=movimiento_form.cleaned_data['nuevo_estado'],
                        nueva_dependencia=movimiento_form.cleaned_data['nueva_dependencia'],
                        observacion=movimiento_form.cleaned_data['observacion'],
                    )
                except ValidationError as exc:
                    messages.error(request, _formatear_error_validacion(exc))
                else:
                    messages.success(
                        request,
                        f'Movimiento registrado correctamente para el radicado {radicado.numero_radicado}.',
                    )
                    return redirect('expediente', numero_radicado=radicado.numero_radicado)
            else:
                messages.error(
                    request,
                    'Complete todos los campos obligatorios para registrar el movimiento.',
                )

        elif accion == 'anular':
            anulacion_form = AnulacionForm(request.POST)
            if anulacion_form.is_valid():
                try:
                    anular_radicado(
                        radicado=radicado,
                        usuario=request.user,
                        motivo=anulacion_form.cleaned_data['motivo'],
                    )
                except ValidationError as exc:
                    messages.error(request, _formatear_error_validacion(exc))
                else:
                    messages.warning(
                        request,
                        f'El radicado {radicado.numero_radicado} ha sido anulado de forma justificada.',
                    )
                    return redirect('expediente', numero_radicado=radicado.numero_radicado)
            else:
                messages.error(
                    request,
                    'Debe indicar un motivo válido para realizar la anulación justificada.',
                )
        else:
            messages.error(request, 'Acción no reconocida.')

    semaforo = obtener_semaforo(radicado)
    dias = semaforo['dias_restantes']
    movimientos = (
        radicado.movimientos.select_related(
            'dependencia_origen',
            'dependencia_destino',
            'usuario',
        )
        .order_by('fecha_movimiento', 'id')
    )
    anulacion = (
        AnulacionJustificada.objects.select_related('usuario_autoriza')
        .filter(radicado=radicado)
        .first()
    )

    return render(
        request,
        'ventanilla/expediente.html',
        {
            'radicado': radicado,
            'semaforo': semaforo,
            'dias_abs': abs(dias) if dias is not None else None,
            'movimientos': movimientos,
            'anulacion': anulacion,
            'movimiento_form': movimiento_form,
            'anulacion_form': anulacion_form,
        },
    )
