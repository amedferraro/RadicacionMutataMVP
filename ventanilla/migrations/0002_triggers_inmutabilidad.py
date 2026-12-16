from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('ventanilla', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=[
                """
                CREATE TRIGGER trg_radicado_no_update_numero
                BEFORE UPDATE ON ventanilla_radicado
                FOR EACH ROW
                BEGIN
                    IF NEW.numero_radicado <> OLD.numero_radicado THEN
                        SIGNAL SQLSTATE '45000' 
                        SET MYSQL_ERRNO = 1644, 
                            MESSAGE_TEXT = 'Prohibido modificar el numero de radicado (Ley 594 / AGN 060)';
                    END IF;
                END;
                """,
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
            ],
            reverse_sql=[
                "DROP TRIGGER IF EXISTS trg_radicado_no_update_numero;",
                "DROP TRIGGER IF EXISTS trg_radicado_no_delete;"
            ]
        ),
    ]
