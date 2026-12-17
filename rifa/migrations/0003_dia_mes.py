import django.core.validators
from django.db import migrations, models


def copiar_fecha(apps, schema_editor):
    Empleado = apps.get_model("rifa", "Empleado")
    for e in Empleado.objects.exclude(fecha_nacimiento=None):
        e.dia, e.mes = e.fecha_nacimiento.day, e.fecha_nacimiento.month
        e.save(update_fields=["dia", "mes"])


class Migration(migrations.Migration):
    dependencies = [("rifa", "0002_fecha_nacimiento")]

    operations = [
        migrations.AddField(
            model_name="empleado",
            name="dia",
            field=models.PositiveSmallIntegerField(
                null=True, verbose_name="día",
                validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(31)],
            ),
        ),
        migrations.AddField(
            model_name="empleado",
            name="mes",
            field=models.PositiveSmallIntegerField(
                null=True,
                validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(12)],
            ),
        ),
        migrations.RunPython(copiar_fecha, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="empleado", name="empleado_nombre_fecha_unico"),
        migrations.RemoveField(model_name="empleado", name="fecha_nacimiento"),
        migrations.AddConstraint(
            model_name="empleado",
            constraint=models.UniqueConstraint(fields=("nombre", "dia", "mes"), name="empleado_nombre_cumple_unico"),
        ),
        migrations.AddIndex(
            model_name="empleado",
            index=models.Index(fields=["mes", "dia"], name="empleado_cumple_idx"),
        ),
    ]
