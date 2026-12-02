"""Lightweight valid PDF 1.4 generator for post-incident & analytics reports."""
from __future__ import annotations


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_text_pdf(title: str, lines: list[str]) -> bytes:
    """Render a multi-line text report into a valid single/multi-page PDF document."""
    page_lines = 46
    chunks = [lines[i : i + page_lines] for i in range(0, max(1, len(lines)), page_lines)]

    objects: list[bytes] = []

    # 1: Catalog, 2: Pages, 3: Font
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    page_refs = " ".join(f"{4 + idx * 2} 0 R" for idx in range(len(chunks)))
    objects.append(f"<< /Type /Pages /Kids [ {page_refs} ] /Count {len(chunks)} >>".encode("latin-1"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for idx, chunk in enumerate(chunks):
        page_obj_id = 4 + idx * 2
        content_obj_id = page_obj_id + 1
        stream_cmds = ["BT", "/F1 14 Tf", "50 760 Td", f"({_pdf_escape(title)}) Tj", "/F1 10 Tf", "0 -24 Td"]
        for line in chunk:
            safe = _pdf_escape(line[:105])
            stream_cmds.append(f"({safe}) Tj")
            stream_cmds.append("0 -14 Td")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_id} 0 R >>".encode("latin-1")
        )
        objects.append(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1") + stream_bytes + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj_id, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_id} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(out)
