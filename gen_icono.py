"""Genera un icono .ico de microfono con los colores de la firma (cyan #59B9C7)."""
from PIL import Image, ImageDraw

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

cyan = (89, 185, 199, 255)    # #59B9C7
white = (255, 255, 255, 255)

# Circulo de fondo cyan
d.ellipse([6, 6, S - 6, S - 6], fill=cyan)

# Microfono blanco encima
d.rounded_rectangle([104, 58, 152, 150], radius=24, fill=white)   # capsula
d.arc([82, 86, 174, 182], start=0, end=180, fill=white, width=11)  # soporte
d.line([128, 182, 128, 208], fill=white, width=11)                # pie
d.line([98, 208, 158, 208], fill=white, width=11)                 # base

# Guardar como .ico multi-resolucion (Windows elige el tamano segun donde se muestre)
img.save(
    "C:/Users/Alvaro/Documents/GitHub/dictado-voz/mic.ico",
    sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print("Icono generado: mic.ico")
