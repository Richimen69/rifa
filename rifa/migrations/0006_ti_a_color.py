"""Cambia los íconos de línea más comunes (ti-…) por su versión a color (fe:…)."""
from django.db import migrations

EQUIVALENTES = {
    "ti-gift": "wrapped-gift", "ti-cpu": "robot", "ti-home": "house", "ti-sparkles": "sparkles",
    "ti-tools-kitchen-2": "cooking", "ti-car": "automobile", "ti-barbell": "person-lifting-weights",
    "ti-shirt": "t-shirt", "ti-gift-card": "credit-card", "ti-plane": "airplane", "ti-star": "star",
    "ti-device-tv": "television", "ti-device-mobile": "mobile-phone", "ti-device-laptop": "laptop",
    "ti-device-tablet": "mobile-phone", "ti-device-watch": "watch", "ti-headphones": "headphone",
    "ti-device-airpods": "headphone", "ti-speakerphone": "speaker-high-volume", "ti-device-speaker": "speaker-high-volume",
    "ti-device-gamepad-2": "video-game", "ti-camera": "camera", "ti-keyboard": "keyboard", "ti-mouse": "computer-mouse",
    "ti-battery-charging": "battery", "ti-coffee": "hot-beverage", "ti-blender": "bowl-with-spoon", "ti-flame": "fire",
    "ti-grill": "fire", "ti-microwave": "cooking", "ti-fridge": "house", "ti-wash-machine": "house",
    "ti-lamp": "light-bulb", "ti-bulb": "light-bulb", "ti-bed": "bed", "ti-armchair": "couch-and-lamp", "ti-sofa": "couch-and-lamp",
    "ti-bath": "bathtub", "ti-tool": "wrench", "ti-tools": "hammer-and-wrench", "ti-hammer": "hammer-and-wrench",
    "ti-plant": "potted-plant", "ti-backpack": "backpack", "ti-briefcase": "briefcase", "ti-wallet": "purse",
    "ti-cup": "teacup-without-handle", "ti-bottle": "cup-with-straw", "ti-jacket": "coat", "ti-shoe": "running-shoe",
    "ti-tie": "necktie", "ti-sunglasses": "sunglasses", "ti-eyeglass": "glasses", "ti-perfume": "lipstick",
    "ti-diamond": "gem-stone", "ti-clock": "alarm-clock", "ti-umbrella": "umbrella", "ti-bike": "bicycle",
    "ti-yoga": "person-lifting-weights", "ti-ball-football": "soccer-ball", "ti-ball-basketball": "basketball",
    "ti-tent": "tent", "ti-cash": "money-bag", "ti-coin": "money-bag", "ti-ticket": "admission-tickets",
    "ti-movie": "clapper-board", "ti-glass-full": "wine-glass", "ti-beer": "beer-mug",
    "ti-glass-champagne": "bottle-with-popping-cork", "ti-cake": "birthday-cake", "ti-candy": "candy", "ti-pizza": "pizza",
    "ti-basket": "basket", "ti-christmas-tree": "christmas-tree", "ti-beach": "beach-with-umbrella", "ti-book": "books",
    "ti-music": "musical-notes", "ti-paw": "dog-face", "ti-baby-carriage": "baby-bottle", "ti-bell": "bell",
    "ti-snowflake": "snowflake",
}


def convertir(apps, schema_editor):
    for modelo in ("Premio", "Categoria"):
        M = apps.get_model("rifa", modelo)
        for ti, fe in EQUIVALENTES.items():
            M.objects.filter(icono=ti).update(icono="fe:" + fe)


class Migration(migrations.Migration):
    dependencies = [("rifa", "0005_iconos_color")]
    operations = [migrations.RunPython(convertir, migrations.RunPython.noop)]
