"""A small drawing for the DXF beam tests. It is read either as a real DXF file (needs ezdxf) or as stand-in entities,
so the same cases also run where ezdxf is not installed."""

import math
from types import SimpleNamespace as NS

from archicad_study_mcp.tools import dxf

UNITS = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0}


class _Entity:
    def __init__(self, kind, layer, **values):
        self.kind, self.dxf = kind, NS(layer=layer, **values)

    def dxftype(self):
        return self.kind


class _Polyline(_Entity):
    def __init__(self, layer, handle, points, closed):
        super().__init__("LWPOLYLINE", layer, handle=handle)
        self.points, self.closed = points, closed

    def get_points(self, fmt):
        return [tuple({"x": p[0], "y": p[1], "b": p[2] if len(p) > 2 else 0.0}[c] for c in fmt) for p in self.points]


class _Text(_Entity):
    """A plain text without format codes, in an ordinary style."""
    has_columns = False
    doc = NS(styles=NS(has_entry=lambda name: True, get=lambda name: NS(
        dxf=NS(flags=0, generation_flags=0, oblique=0.0, width=1.0, font="arial.ttf", bigfont=""),
        get_extended_font_data=lambda: ("", False, False))))

    def __init__(self, *args, **values):
        super().__init__(*args, **values)
        self.text, self.dxf.hasattr = self.dxf.text, lambda name: hasattr(self.dxf, name)

    def plain_text(self, fast=True):
        return self.text

    def get_rotation(self):
        return self.dxf.rotation


class Drawing:
    def __init__(self, units=4, turn=0.0, at=(0.0, 0.0)):
        self.units, self.turn, self.offset, self.items = units, math.radians(turn), at, []

    def _pt(self, p):
        c, s = math.cos(self.turn), math.sin(self.turn)
        return (p[0] * c - p[1] * s + self.offset[0], p[0] * s + p[1] * c + self.offset[1], *p[2:])

    def line(self, a, b, layer="B"):
        self.items.append(("line", layer, self._pt(a), self._pt(b)))
        return self

    def beam(self, x0, y0, x1, y1, layer="B"):
        """The two long sides of a horizontal or vertical beam that fills this rectangle."""
        if x1 - x0 >= y1 - y0:
            return self.line((x0, y0), (x1, y0), layer).line((x0, y1), (x1, y1), layer)
        return self.line((x0, y0), (x0, y1), layer).line((x1, y0), (x1, y1), layer)

    def poly(self, points, closed=True, layer="B"):
        self.items.append(("poly", layer, [self._pt(p) for p in points], closed))
        return self

    def box(self, x0, y0, x1, y1, layer="B"):
        return self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True, layer)

    def text(self, text, at, rotation=0.0, layer="T", mtext=False, height=0.0001, align=None):
        """align: (halign, valign) of a TEXT, attachment point of an MTEXT. The default height makes the text a point."""
        align = align or (1 if mtext else (0, 0))
        self.items.append(("mtext" if mtext else "text", layer, text, self._pt(at), rotation + math.degrees(self.turn), height, align))
        return self

    def stand_in(self, monkeypatch):
        out = []
        for n, (kind, layer, *v) in enumerate(self.items):
            handle = f"{n + 1:X}"
            if kind == "line":
                out.append(_Entity("LINE", layer, handle=handle, start=NS(x=v[0][0], y=v[0][1]), end=NS(x=v[1][0], y=v[1][1])))
            elif kind == "poly":
                out.append(_Polyline(layer, handle, *v))
            else:
                at = NS(x=v[1][0], y=v[1][1])
                size = ({"char_height": v[3], "attachment_point": v[4]} if kind == "mtext" else
                        {"height": v[3], "halign": v[4][0], "valign": v[4][1], "align_point": at, "width": 1.0})
                out.append(_Text(kind.upper(), layer, handle=handle, text=v[0], insert=at, rotation=v[2], **size))

        def query(q):
            kinds, _, rest = q.partition("[")
            layer = rest.split('"')[1]
            return [e for e in out if e.dxf.layer == layer and (kinds == "*" or e.kind in kinds.split())]
        doc = NS(modelspace=lambda: NS(query=query))
        monkeypatch.setattr(dxf, "_open", lambda path: (doc, UNITS.get(self.units), self.units))
        return "plan.dxf"

    def save(self, folder):
        import ezdxf
        doc = ezdxf.new()
        doc.header["$INSUNITS"] = self.units
        msp = doc.modelspace()
        for kind, layer, *v in self.items:
            on = {"layer": layer}
            if kind == "line":
                msp.add_line(v[0], v[1], dxfattribs=on)
            elif kind == "poly":
                msp.add_lwpolyline([(*p[:2], p[2] if len(p) > 2 else 0) for p in v[0]], format="xyb", close=v[1], dxfattribs=on)
            elif kind == "text":
                msp.add_text(v[0], dxfattribs=on | {"insert": v[1][:2], "rotation": v[2], "height": v[3]}
                             | ({"halign": v[4][0], "valign": v[4][1], "align_point": v[1][:2]} if any(v[4]) else {}))
            else:
                msp.add_mtext(v[0], dxfattribs=on | {"insert": v[1][:2], "rotation": v[2], "char_height": v[3],
                                                     "attachment_point": v[4]})
        path = str(folder / "plan.dxf")
        doc.saveas(path)
        return path
