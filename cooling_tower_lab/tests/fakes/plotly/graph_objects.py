"""Stand-in for plotly.graph_objects: accepts anything, records it (smoke tests only)."""
class _Obj:
    def __init__(self, *a, **k): self.kw = k

class Scatter(_Obj): pass
class Scatter3d(_Obj): pass
class Mesh3d(_Obj): pass
class Bar(_Obj): pass
class Frame(_Obj): pass

class Figure:
    def __init__(self, data=None, **k):
        self.data = [] if data is None else ([data] if not isinstance(data, list) else list(data))
        self.frames = []
        self.layout = {}
    def add_trace(self, t, **k): self.data.append(t)
    def update_layout(self, **k): self.layout.update(k)
    def update_xaxes(self, **k): pass
    def update_yaxes(self, **k): pass
    def add_vline(self, **k): pass
    def add_hline(self, **k): pass
