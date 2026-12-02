"""Offline exchange of the existing public certificate bundle."""
from io import BytesIO

import qrcode
import zxingcpp
from PIL import Image


def render_bundle(payload):
    image = qrcode.make(payload, box_size=5, border=4)
    with BytesIO() as output:
        image.save(output, format="PNG")
        return output.getvalue()


def read_bundle(path):
    with Image.open(path) as image:
        if image.width * image.height > 24_000_000:
            raise ValueError("Select a cropped QR image under 24 megapixels")
        result = zxingcpp.read_barcode(image.convert("L"), formats=zxingcpp.BarcodeFormat.QRCode)
    if result is None or not result.valid or not 0 < len(result.text) <= 24000:
        raise ValueError("No readable pairing QR code")
    return result.text
