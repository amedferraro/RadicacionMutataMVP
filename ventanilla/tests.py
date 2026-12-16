"""
Suite de pruebas automatizadas QA — Ventanilla Única de Correspondencia (Alcaldía de Mutatá).

Valida los Criterios de Aceptación normativos y técnicos del MVP:
- CA-NOR-01: Inmutabilidad de radicados a nivel de base de datos (triggers SQLSTATE 45000 / 1644)
- CA-NOR-02: Validación de campos obligatorios en servicio y vista POST /radicar/
- CA-NOR-03: Cálculo estricto de días hábiles descontando sábados, domingos y festivos
- CA-NOR-04: Trazabilidad completa de historial, anulación justificada y bloqueo posterior
- CA-TEC-01: Generación atómica concurrente de consecutivos sin duplicados ni saltos
- CA-TEC-02: Clasificación del semáforo legal Ley 1755 (verde, naranja, rojo, gris, azul)

Prerrequisito en MariaDB (ejecutar una vez en el contenedor `db` si `ventanilla_user`
no tiene permisos sobre la base de datos de pruebas):
    GRANT ALL PRIVILEGES ON test_ventanilla_mutata.* TO 'ventanilla_user'@'%';
    FLUSH PRIVILEGES;

Ejecución:
    docker compose exec -T web python manage.py test ventanilla -v 2
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import threading
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import DatabaseError, OperationalError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from ventanilla.models import (
    AnulacionJustificada,
    Dependencia,
    DiaFestivo,
    HistorialMovimiento,
    Radicado,
    SecuenciaConsecutivo,
    TipoDocumento,
)
from ventanilla.services import (
    anular_radicado,
    calcular_fecha_limite,
    crear_radicado_atomico,
    obtener_semaforo,
    registrar_movimiento,
)

User = get_user_model()
BOGOTA_TZ = ZoneInfo('America/Bogota')


class VentanillaNormativaTestCase(TestCase):
    """Pruebas funcionales y normativas (CA-NOR-01..04 y CA-TEC-02)."""

    def setUp(self):
        self.dep_planeacion = Dependencia.objects.create(
            nombre='Planeación',
            codigo='PLANEACION',
            activa=True,
        )
        self.dep_hacienda = Dependencia.objects.create(
            nombre='Hacienda',
            codigo='HACIENDA',
            activa=True,
        )
        self.usuario = User.objects.create_user(
            username='qa_ventanilla',
            password='QaPassword2026*',
            first_name='Auxiliar',
            last_name='QA',
            cargo='Auxiliar de Ventanilla Única',
            dependencia=self.dep_planeacion,
        )
        self.tipo_cex = TipoDocumento.objects.create(
            prefijo='CEX',
            nombre='Comunicación Externa',
            dias_habiles_plazo=15,
        )
        self.tipo_cin = TipoDocumento.objects.create(
            prefijo='CIN',
            nombre='Comunicación Interna',
            dias_habiles_plazo=10,
        )
        self.tipo_dec = TipoDocumento.objects.create(
            prefijo='DEC',
            nombre='Decreto',
            dias_habiles_plazo=0,
        )

    def test_ca_nor_01_inmutabilidad_trigger_1644(self):
        """
        CA-NOR-01: Los triggers de MariaDB impiden modificar `numero_radicado`
        o eliminar físicamente un radicado (error MySQL/MariaDB 1644).
        """
        radicado = crear_radicado_atomico(
            usuario=self.usuario,
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Ciudadano Prueba Trigger',
            asunto='Verificación de inmutabilidad en motor MariaDB',
        )
        numero_original = radicado.numero_radicado

        # 1. Intento de UPDATE sobre numero_radicado con SQL crudo
        with self.assertRaises((OperationalError, DatabaseError)) as ctx_update:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE ventanilla_radicado SET numero_radicado = 'ALTERADO' WHERE id = %s",
                        [radicado.pk],
                    )
        self.assertIn('1644', str(ctx_update.exception))

        # 2. Intento de DELETE físico con SQL crudo
        with self.assertRaises((OperationalError, DatabaseError)) as ctx_delete:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        'DELETE FROM ventanilla_radicado WHERE id = %s',
                        [radicado.pk],
                    )
        self.assertIn('1644', str(ctx_delete.exception))

        # Confirmar integridad del registro original
        radicado.refresh_from_db()
        self.assertEqual(radicado.numero_radicado, numero_original)

    def test_ca_nor_02_campos_obligatorios(self):
        """
        CA-NOR-02: Tanto el servicio como el formulario POST /radicar/ rechazan
        solicitudes con campos obligatorios faltantes o solo con espacios.
        """
        casos_invalidos = [
            (self.tipo_cex, self.dep_planeacion, '', 'Asunto válido'),
            (self.tipo_cex, self.dep_planeacion, '   ', 'Asunto válido'),
            (self.tipo_cex, self.dep_planeacion, 'Remitente válido', ''),
            (self.tipo_cex, self.dep_planeacion, 'Remitente válido', '   '),
            (None, self.dep_planeacion, 'Remitente válido', 'Asunto válido'),
            (self.tipo_cex, None, 'Remitente válido', 'Asunto válido'),
        ]

        for tipo_doc, dep, remitente, asunto in casos_invalidos:
            with self.assertRaises(ValidationError):
                crear_radicado_atomico(
                    usuario=self.usuario,
                    tipo_documento=tipo_doc,
                    dependencia_destino=dep,
                    remitente=remitente,
                    asunto=asunto,
                )

        self.assertEqual(Radicado.objects.count(), 0)

        # Verificación vía vista POST /radicar/ incompleto
        self.client.force_login(self.usuario)
        response = self.client.post(
            reverse('radicar'),
            data={
                'tipo_documento': self.tipo_cex.pk,
                'dependencia_destino': '',
                'remitente': '   ',
                'asunto': '',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Radicado.objects.count(), 0)
        form = response.context['form']
        self.assertFalse(form.is_valid())
        self.assertIn('dependencia_destino', form.errors)
        self.assertIn('remitente', form.errors)
        self.assertIn('asunto', form.errors)

    def test_ca_nor_03_dias_habiles_festivos(self):
        """
        CA-NOR-03: `calcular_fecha_limite` descuenta sábados, domingos y festivos
        registrados en `DiaFestivo` para CEX (15 días hábiles) y CIN (10 días hábiles).
        """
        # Festivos explícitos: jueves 2 abr, viernes 3 abr y lunes 6 abr de 2026
        DiaFestivo.objects.create(fecha=date(2026, 4, 2), descripcion='Jueves Santo')
        DiaFestivo.objects.create(fecha=date(2026, 4, 3), descripcion='Viernes Santo')
        DiaFestivo.objects.create(fecha=date(2026, 4, 6), descripcion='Lunes Festivo QA')

        fecha_inicio = date(2026, 3, 30)  # Lunes

        # CIN (10 días hábiles):
        # Mar 31 (1), Mié 1 (2) -> salta Jue 2, Vie 3, Sáb 4, Dom 5, Lun 6 ->
        # Mar 7 (3), Mié 8 (4), Jue 9 (5), Vie 10 (6) -> salta Sáb 11, Dom 12 ->
        # Lun 13 (7), Mar 14 (8), Mié 15 (9), Jue 16 (10)
        limite_cin = calcular_fecha_limite(fecha_inicio, self.tipo_cin.dias_habiles_plazo)
        self.assertEqual(limite_cin, date(2026, 4, 16))

        # CEX (15 días hábiles):
        # Continúa: Vie 17 (11) -> salta Sáb 18, Dom 19 ->
        # Lun 20 (12), Mar 21 (13), Mié 22 (14), Jue 23 (15)
        limite_cex = calcular_fecha_limite(fecha_inicio, self.tipo_cex.dias_habiles_plazo)
        self.assertEqual(limite_cex, date(2026, 4, 23))

        # Documento sin plazo legal (0 días hábiles)
        self.assertIsNone(calcular_fecha_limite(fecha_inicio, self.tipo_dec.dias_habiles_plazo))

    def test_ca_nor_04_trazabilidad_auditoria(self):
        """
        CA-NOR-04: El ciclo radicar -> trasladar/EN_TRAMITE -> anular deja 3 eventos
        inmutables en orden con usuario y fecha, crea AnulacionJustificada, conserva
        el Radicado en BD y bloquea modificaciones posteriores.
        """
        # 1. Radicar
        radicado = crear_radicado_atomico(
            usuario=self.usuario,
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='María Ciudadana',
            asunto='Derecho de petición sobre vía terciaria',
        )

        # 2. Trasladar / cambiar a EN_TRAMITE
        registrar_movimiento(
            radicado=radicado,
            usuario=self.usuario,
            nuevo_estado='EN_TRAMITE',
            nueva_dependencia=self.dep_hacienda,
            observacion='Traslado por competencia presupuestal a Hacienda.',
        )

        # 3. Anular con justificación
        motivo_anulacion = 'Radicado duplicado por error operativo de ventanilla.'
        anulacion = anular_radicado(
            radicado=radicado,
            usuario=self.usuario,
            motivo=motivo_anulacion,
        )

        # Verificar 3 movimientos en orden cronológico con usuario y timestamp
        movimientos = list(
            HistorialMovimiento.objects.filter(radicado=radicado).order_by('fecha_movimiento', 'id')
        )
        self.assertEqual(len(movimientos), 3)
        self.assertEqual((movimientos[0].estado_anterior, movimientos[0].estado_nuevo), ('', 'RADICADO'))
        self.assertEqual((movimientos[1].estado_anterior, movimientos[1].estado_nuevo), ('RADICADO', 'EN_TRAMITE'))
        self.assertEqual(movimientos[1].dependencia_origen, self.dep_planeacion)
        self.assertEqual(movimientos[1].dependencia_destino, self.dep_hacienda)
        self.assertEqual((movimientos[2].estado_anterior, movimientos[2].estado_nuevo), ('EN_TRAMITE', 'ANULADO'))

        for mov in movimientos:
            self.assertEqual(mov.usuario, self.usuario)
            self.assertIsNotNone(mov.fecha_movimiento)

        # Verificar registro en AnulacionJustificada y permanencia física del Radicado
        self.assertTrue(AnulacionJustificada.objects.filter(pk=anulacion.pk, radicado=radicado).exists())
        self.assertEqual(anulacion.motivo, motivo_anulacion)
        self.assertEqual(anulacion.usuario_autoriza, self.usuario)
        self.assertTrue(Radicado.objects.filter(pk=radicado.pk, estado='ANULADO').exists())

        # Cualquier modificación o segunda anulación posterior lanza ValidationError
        with self.assertRaises(ValidationError):
            registrar_movimiento(
                radicado=radicado,
                usuario=self.usuario,
                nuevo_estado='RESPONDIDO',
                nueva_dependencia=self.dep_planeacion,
                observacion='Intento inválido sobre radicado anulado.',
            )

        with self.assertRaises(ValidationError):
            anular_radicado(
                radicado=radicado,
                usuario=self.usuario,
                motivo='Intento de doble anulación.',
            )

    def test_ca_tec_02_semaforo_colores(self):
        """
        CA-TEC-02: `obtener_semaforo` clasifica exactamente en verde (>3),
        naranja (0..3), rojo (<0), gris (RESPONDIDO/ANULADO) y azul (sin plazo).
        """
        hoy = timezone.localtime(timezone.now(), BOGOTA_TZ).date()

        rad_verde = Radicado.objects.create(
            numero_radicado='CEX202601010001',
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Remitente Verde',
            asunto='Asunto en tiempo',
            fecha_limite_respuesta=calcular_fecha_limite(hoy, 6),
            estado='EN_TRAMITE',
            usuario_radicador=self.usuario,
        )
        sem_verde = obtener_semaforo(rad_verde)
        self.assertEqual(sem_verde['color'], 'verde')
        self.assertGreater(sem_verde['dias_restantes'], 3)

        rad_naranja_3 = Radicado.objects.create(
            numero_radicado='CEX202601010002',
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Remitente Naranja 3',
            asunto='Asunto próximo a vencer (3 días)',
            fecha_limite_respuesta=calcular_fecha_limite(hoy, 3),
            estado='EN_TRAMITE',
            usuario_radicador=self.usuario,
        )
        sem_naranja_3 = obtener_semaforo(rad_naranja_3)
        self.assertEqual(sem_naranja_3['color'], 'naranja')
        self.assertEqual(sem_naranja_3['dias_restantes'], 3)

        rad_naranja_0 = Radicado.objects.create(
            numero_radicado='CEX202601010003',
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Remitente Naranja 0',
            asunto='Asunto vence hoy',
            fecha_limite_respuesta=hoy,
            estado='RADICADO',
            usuario_radicador=self.usuario,
        )
        sem_naranja_0 = obtener_semaforo(rad_naranja_0)
        self.assertEqual(sem_naranja_0['color'], 'naranja')
        self.assertEqual(sem_naranja_0['dias_restantes'], 0)

        rad_rojo = Radicado.objects.create(
            numero_radicado='CEX202601010004',
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Remitente Rojo',
            asunto='Asunto vencido',
            fecha_limite_respuesta=hoy - timedelta(days=5),
            estado='EN_TRAMITE',
            usuario_radicador=self.usuario,
        )
        sem_rojo = obtener_semaforo(rad_rojo)
        self.assertEqual(sem_rojo['color'], 'rojo')
        self.assertLess(sem_rojo['dias_restantes'], 0)

        rad_respondido = Radicado.objects.create(
            numero_radicado='CEX202601010005',
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Remitente Respondido',
            asunto='Asunto respondido',
            fecha_limite_respuesta=hoy - timedelta(days=5),
            estado='RESPONDIDO',
            usuario_radicador=self.usuario,
        )
        sem_resp = obtener_semaforo(rad_respondido)
        self.assertEqual(sem_resp['color'], 'gris')
        self.assertIsNone(sem_resp['dias_restantes'])

        rad_anulado = Radicado.objects.create(
            numero_radicado='CEX202601010006',
            tipo_documento=self.tipo_cex,
            dependencia_destino=self.dep_planeacion,
            remitente='Remitente Anulado',
            asunto='Asunto anulado',
            fecha_limite_respuesta=calcular_fecha_limite(hoy, 10),
            estado='ANULADO',
            usuario_radicador=self.usuario,
        )
        sem_anu = obtener_semaforo(rad_anulado)
        self.assertEqual(sem_anu['color'], 'gris')
        self.assertIsNone(sem_anu['dias_restantes'])

        rad_azul = Radicado.objects.create(
            numero_radicado='DEC202601010001',
            tipo_documento=self.tipo_dec,
            dependencia_destino=self.dep_planeacion,
            remitente='Despacho del Alcalde',
            asunto='Decreto municipal sin plazo legal',
            fecha_limite_respuesta=None,
            estado='RADICADO',
            usuario_radicador=self.usuario,
        )
        sem_azul = obtener_semaforo(rad_azul)
        self.assertEqual(sem_azul['color'], 'azul')
        self.assertEqual(sem_azul['etiqueta'], 'Sin plazo legal')
        self.assertIsNone(sem_azul['dias_restantes'])


class VentanillaConcurrenciaTransactionTestCase(TransactionTestCase):
    """Prueba de concurrencia real sobre transacciones confirmadas (CA-TEC-01)."""

    def _fixture_teardown(self):
        """
        Django ejecuta `DELETE FROM ventanilla_radicado` durante el flush de
        TransactionTestCase, lo que dispara intencionalmente `trg_radicado_no_delete`.
        En el desmontaje de la BD temporal de pruebas suspendemos y restauramos
        el trigger para permitir la limpieza entre pruebas sin afectar su vigencia.
        """
        with connection.cursor() as cursor:
            cursor.execute('DROP TRIGGER IF EXISTS trg_radicado_no_delete;')
        try:
            super()._fixture_teardown()
        finally:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    CREATE TRIGGER trg_radicado_no_delete
                    BEFORE DELETE ON ventanilla_radicado
                    FOR EACH ROW
                    BEGIN
                        SIGNAL SQLSTATE '45000'
                        SET MYSQL_ERRNO = 1644,
                            MESSAGE_TEXT = 'Prohibido eliminar fisicamente un radicado. Use anulacion justificada.';
                    END;
                    """
                )

    def setUp(self):
        self.dep = Dependencia.objects.create(
            nombre='Secretaría General',
            codigo='SEC_GEN',
            activa=True,
        )
        self.usuario = User.objects.create_user(
            username='qa_concurrencia',
            password='QaPassword2026*',
            cargo='Auxiliar Concurrencia',
            dependencia=self.dep,
        )
        self.tipo_cex = TipoDocumento.objects.create(
            prefijo='CEX',
            nombre='Comunicación Externa',
            dias_habiles_plazo=15,
        )

    def test_ca_tec_01_concurrencia_simultanea(self):
        """
        CA-TEC-01: 5 hilos radicando simultáneamente el mismo prefijo (CEX) el mismo día
        generan exactamente 5 consecutivos continuos (0001 a 0005), sin duplicados ni saltos,
        dejando SecuenciaConsecutivo.ultimo_numero == 5.
        """
        total_hilos = 5
        barrera = threading.Barrier(total_hilos)

        def tarea_radicar(indice):
            try:
                barrera.wait(timeout=10)
                rad = crear_radicado_atomico(
                    usuario=self.usuario,
                    tipo_documento=self.tipo_cex,
                    dependencia_destino=self.dep,
                    remitente=f'Ciudadano Concurrente {indice}',
                    asunto=f'Petición simultánea #{indice}',
                )
                return rad.numero_radicado
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=total_hilos) as executor:
            futuros = [executor.submit(tarea_radicar, i) for i in range(1, total_hilos + 1)]
            numeros_generados = [f.result() for f in futuros]

        fecha_aaaammdd = timezone.localtime(timezone.now(), BOGOTA_TZ).date().strftime('%Y%m%d')
        esperados = {f'CEX{fecha_aaaammdd}{i:04d}' for i in range(1, total_hilos + 1)}

        self.assertEqual(len(numeros_generados), total_hilos)
        self.assertEqual(set(numeros_generados), esperados)
        self.assertEqual(Radicado.objects.count(), total_hilos)

        secuencia = SecuenciaConsecutivo.objects.get(
            prefijo='CEX',
            fecha_aaaammdd=fecha_aaaammdd,
        )
        self.assertEqual(secuencia.ultimo_numero, total_hilos)
