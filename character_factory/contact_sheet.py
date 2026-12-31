"""Assemble the four rendered views with Pillow."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    sheet = Image.new("RGB", (1280, 792), "#18222e")
    draw = ImageDraw.Draw(sheet)
    for index, name in enumerate(("front", "side", "back", "three-quarter")):
        x, y = (index % 2)*640, (index // 2)*396
        with Image.open(args.output / f"{name}.png") as image:
            if image.size != (1280, 720):
                raise ValueError(f"Unexpected render size for {name}: {image.size}")
            tile = image.convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x,y+36))
        draw.text((x+16,y+12), f"RAVEN v001   /   {name.upper()}", fill="#eff4ff")
    sheet.save(args.output / "contact-sheet.png")


if __name__ == "__main__":
    main()
