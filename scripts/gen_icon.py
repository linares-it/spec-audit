from PIL import Image, ImageDraw, ImageFont

size = 256
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# Contenedor estilo EL (#131C31 con borde #334155)
draw.rounded_rectangle([8, 8, size - 8, size - 8], radius=48, fill="#131C31", outline="#334155", width=6)

# Acento azul superior (#3B82F6)
draw.rounded_rectangle([72, 34, size - 72, 46], radius=6, fill="#3B82F6")

# Monograma "SA"
try:
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 112)
except OSError:
    font = ImageFont.load_default()

bbox = draw.textbbox((0, 0), "SA", font=font)
w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
draw.text(((size - w) / 2, (size - h) / 2 - 4), "SA", fill="#FFFFFF", font=font)

img.save("assets/icon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("Icono generado en assets/icon.ico")