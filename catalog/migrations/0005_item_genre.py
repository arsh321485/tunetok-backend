from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0004_audio_folder"),
    ]

    operations = [
        migrations.AddField(
            model_name="item",
            name="genre",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name="item",
            name="genre_bpm",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
    ]
