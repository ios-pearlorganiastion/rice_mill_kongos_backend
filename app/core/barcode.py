import base64
import io
import barcode
from barcode.writer import SVGWriter


def generate_barcode_svg_bytes(data: str) -> bytes:
    """Generate a Code 128 barcode as SVG bytes."""
    code128_cls = barcode.get_barcode_class("code128")
    barcode_instance = code128_cls(data, writer=SVGWriter())
    buffer = io.BytesIO()
    barcode_instance.write(
        buffer,
        options={
            "module_width": 0.35,
            "module_height": 12.0,
            "quiet_zone": 2.5,
            "font_size": 9,
            "text_distance": 3.0,
            "write_text": True,
        },
    )
    return buffer.getvalue()


def generate_barcode_base64(data: str) -> str:
    """Generate a Code 128 barcode as a base64-encoded SVG data URI string."""
    svg_bytes = generate_barcode_svg_bytes(data)
    encoded = base64.b64encode(svg_bytes).decode("utf-8")
    return f"data:image/svg+xml;base64,{encoded}"
