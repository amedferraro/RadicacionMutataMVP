from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from ventanilla.models import (
    Dependencia,
    TipoDocumento,
    SecuenciaConsecutivo,
    Radicado,
    HistorialMovimiento,
    DiaFestivo,
)

User = get_user_model()


class Command(BaseCommand):
    help = 'Carga datos iniciales para el MVP de la Ventanilla Única de Mutatá (Ley 594 / AGN 060 / Ley 1755)'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Iniciando carga de datos iniciales...'))

        # 1. Dependencias (10)
        dependencias_data = [
            ('Despacho del Alcalde', 'DESPACHO'),
            ('Secretaría General', 'SEC_GEN'),
            ('Planeación', 'PLANEACION'),
            ('Hacienda', 'HACIENDA'),
            ('Obras Públicas', 'OBRAS'),
            ('Salud', 'SALUD'),
            ('Educación', 'EDUCACION'),
            ('Gobierno', 'GOBIERNO'),
            ('Agricultura', 'AGRICULTURA'),
            ('Control Interno', 'CONTROL_INTERNO'),
        ]
        deps = {}
        for nombre, codigo in dependencias_data:
            dep, created = Dependencia.objects.get_or_create(
                codigo=codigo,
                defaults={'nombre': nombre, 'activa': True}
            )
            deps[codigo] = dep
            if created:
                self.stdout.write(f'Dependencia creada: {nombre}')

        # 2. Usuarios
        admin_user, admin_created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@mutata.gov.co',
                'first_name': 'Administrador',
                'last_name': 'Sistema',
                'is_superuser': True,
                'is_staff': True,
                'is_active': True,
                'cargo': 'Administrador del Sistema',
                'dependencia': deps.get('SEC_GEN'),
            }
        )
        if admin_created or not admin_user.check_password('AdminMutata2026*'):
            admin_user.set_password('AdminMutata2026*')
            admin_user.save()
            self.stdout.write('Superusuario admin configurado.')

        ventanilla_user, vent_created = User.objects.get_or_create(
            username='ventanilla',
            defaults={
                'email': 'ventanilla@mutata.gov.co',
                'first_name': 'Funcionario',
                'last_name': 'Ventanilla',
                'is_staff': True,
                'is_active': True,
                'cargo': 'Auxiliar de Ventanilla Única',
                'dependencia': deps.get('SEC_GEN'),
            }
        )
        if vent_created or not ventanilla_user.check_password('Mutata2026*'):
            ventanilla_user.set_password('Mutata2026*')
            ventanilla_user.save()
            self.stdout.write('Usuario funcionario ventanilla configurado.')

        # 3. Tipos Documentales (5)
        tipos_data = [
            ('CEX', 'Comunicación Externa', 15),
            ('CIN', 'Comunicación Interna', 10),
            ('DEC', 'Decreto', 0),
            ('RES', 'Resolución', 0),
            ('CIR', 'Circular', 0),
        ]
        tipos_docs = {}
        for prefijo, nombre, dias in tipos_data:
            td, created = TipoDocumento.objects.get_or_create(
                prefijo=prefijo,
                defaults={'nombre': nombre, 'dias_habiles_plazo': dias}
            )
            tipos_docs[prefijo] = td
            if created:
                self.stdout.write(f'Tipo de documento creado: {nombre}')

        # 4. Festivos oficiales Colombia 2026 y 2027
        festivos_data = [
            # 2026
            (date(2026, 1, 1), 'Año Nuevo'),
            (date(2026, 1, 12), 'Día de los Reyes Magos'),
            (date(2026, 3, 23), 'Día de San José'),
            (date(2026, 4, 2), 'Jueves Santo'),
            (date(2026, 4, 3), 'Viernes Santo'),
            (date(2026, 5, 1), 'Día del Trabajo'),
            (date(2026, 5, 18), 'Ascensión del Señor'),
            (date(2026, 6, 8), 'Corpus Christi'),
            (date(2026, 6, 15), 'Sagrado Corazón'),
            (date(2026, 7, 6), 'San Pedro y San Pablo'),
            (date(2026, 7, 20), 'Día de la Independencia'),
            (date(2026, 8, 7), 'Batalla de Boyacá'),
            (date(2026, 8, 17), 'Asunción de la Virgen'),
            (date(2026, 10, 12), 'Día de la Raza'),
            (date(2026, 11, 2), 'Todos los Santos'),
            (date(2026, 11, 16), 'Independencia de Cartagena'),
            (date(2026, 12, 8), 'Inmaculada Concepción'),
            (date(2026, 12, 25), 'Navidad'),
            # 2027
            (date(2027, 1, 1), 'Año Nuevo'),
            (date(2027, 1, 11), 'Día de los Reyes Magos'),
            (date(2027, 3, 22), 'Día de San José'),
            (date(2027, 3, 25), 'Jueves Santo'),
            (date(2027, 3, 26), 'Viernes Santo'),
            (date(2027, 5, 1), 'Día del Trabajo'),
            (date(2027, 5, 10), 'Ascensión del Señor'),
            (date(2027, 5, 31), 'Corpus Christi'),
            (date(2027, 6, 7), 'Sagrado Corazón'),
            (date(2027, 7, 5), 'San Pedro y San Pablo'),
            (date(2027, 7, 20), 'Día de la Independencia'),
            (date(2027, 8, 9), 'Batalla de Boyacá'),
            (date(2027, 8, 16), 'Asunción de la Virgen'),
            (date(2027, 10, 18), 'Día de la Raza'),
            (date(2027, 11, 1), 'Todos los Santos'),
            (date(2027, 11, 15), 'Independencia de Cartagena'),
            (date(2027, 12, 8), 'Inmaculada Concepción'),
            (date(2027, 12, 25), 'Navidad'),
        ]
        for fecha_f, desc in festivos_data:
            DiaFestivo.objects.get_or_create(
                fecha=fecha_f,
                defaults={'descripcion': desc}
            )
        self.stdout.write('Días festivos de Colombia 2026 y 2027 cargados.')

        # 5. Radicados de prueba (4) con formato oficial PREFIJO + AAAAMMDD + 0001
        hoy = timezone.localdate()
        fecha_aaaammdd = hoy.strftime('%Y%m%d')

        radicados_prueba = [
            {
                'prefijo': 'CEX',
                'tipo_doc': tipos_docs['CEX'],
                'destino': deps['PLANEACION'],
                'remitente': 'Juan Pérez (Ciudadano)',
                'asunto': 'Solicitud de licencia de construcción vereda La Hoz',
                'estado': 'EN_TRAMITE',
                'delta_limite': 10,  # Verde
                'observacion': 'Radicado asignado a Planeación para revisión técnica.',
            },
            {
                'prefijo': 'CIN',
                'tipo_doc': tipos_docs['CIN'],
                'destino': deps['HACIENDA'],
                'remitente': 'María Gómez (Jefe Presupuesto)',
                'asunto': 'Informe ejecución presupuestal Q1',
                'estado': 'EN_TRAMITE',
                'delta_limite': 2,  # Naranja
                'observacion': 'En trámite de revisión por Secretaría de Hacienda.',
            },
            {
                'prefijo': 'DEC',
                'tipo_doc': tipos_docs['DEC'],
                'destino': deps['SALUD'],
                'remitente': 'Ministerio de Salud',
                'asunto': 'Alerta epidemiológica dengue municipio de Mutatá',
                'estado': 'EN_TRAMITE',
                'delta_limite': -4,  # Rojo (vencido)
                'observacion': 'Radicado con plazo vencido pendiente de atención urgente.',
            },
            {
                'prefijo': 'RES',
                'tipo_doc': tipos_docs['RES'],
                'destino': deps['OBRAS'],
                'remitente': 'Carlos Ruiz (Contratista)',
                'asunto': 'Entrega acta parcial obra polideportivo municipal',
                'estado': 'RESPONDIDO',
                'delta_limite': -10,
                'observacion': 'Radicado respondido satisfactoriamente mediante oficio de salida.',
            },
        ]

        for item in radicados_prueba:
            prefijo = item['prefijo']
            numero_radicado = f'{prefijo}{fecha_aaaammdd}0001'

            secuencia, _ = SecuenciaConsecutivo.objects.get_or_create(
                prefijo=prefijo,
                fecha_aaaammdd=fecha_aaaammdd,
                defaults={'ultimo_numero': 1},
            )
            if secuencia.ultimo_numero < 1:
                secuencia.ultimo_numero = 1
                secuencia.save(update_fields=['ultimo_numero'])

            radicado, created = Radicado.objects.get_or_create(
                numero_radicado=numero_radicado,
                defaults={
                    'tipo_documento': item['tipo_doc'],
                    'dependencia_destino': item['destino'],
                    'remitente': item['remitente'],
                    'asunto': item['asunto'],
                    'fecha_limite_respuesta': hoy + timedelta(days=item['delta_limite']),
                    'estado': item['estado'],
                    'usuario_radicador': ventanilla_user,
                }
            )
            if created:
                # Crear HistorialMovimiento inicial
                HistorialMovimiento.objects.create(
                    radicado=radicado,
                    estado_anterior='',
                    estado_nuevo='RADICADO',
                    dependencia_origen=None,
                    dependencia_destino=item['destino'],
                    observacion='Radicación inicial en ventanilla.',
                    usuario=ventanilla_user,
                )
                if item['estado'] == 'RESPONDIDO':
                    HistorialMovimiento.objects.create(
                        radicado=radicado,
                        estado_anterior='RADICADO',
                        estado_nuevo='RESPONDIDO',
                        dependencia_origen=item['destino'],
                        dependencia_destino=item['destino'],
                        observacion=item['observacion'],
                        usuario=ventanilla_user,
                    )
                else:
                    HistorialMovimiento.objects.create(
                        radicado=radicado,
                        estado_anterior='RADICADO',
                        estado_nuevo='EN_TRAMITE',
                        dependencia_origen=item['destino'],
                        dependencia_destino=item['destino'],
                        observacion=item['observacion'],
                        usuario=ventanilla_user,
                    )
                self.stdout.write(f'Radicado de prueba creado: {numero_radicado}')

        self.stdout.write(self.style.SUCCESS('¡Datos iniciales cargados exitosamente!'))
