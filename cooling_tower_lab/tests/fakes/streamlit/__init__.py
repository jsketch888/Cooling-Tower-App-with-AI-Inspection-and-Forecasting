"""Minimal stand-in for Streamlit, only for smoke-testing app.py logic (not the real UI)."""
BUTTONS_TRUE = set()
CALLS = {"plotly_chart": 0, "metric": 0, "warning": 0, "error": 0, "html": 0, "markdown": 0}
HTML_SIZES = []


class _State(dict):
    def __getattr__(self, k): return self[k]
    def __setattr__(self, k, v): self[k] = v


session_state = _State()


class _Ctx:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return globals()[name]


sidebar = _Ctx()


def _val(key, default):
    if key is not None:
        if key not in session_state:
            session_state[key] = default
        return session_state[key]
    return default


def set_page_config(**k): pass
def title(*a, **k): pass
def header(*a, **k): pass
def subheader(*a, **k): pass
def caption(*a, **k): pass
def write(*a, **k): pass
def success(*a, **k): pass
def info(*a, **k): pass
def table(df, **k): assert hasattr(df, "shape")
def dataframe(df, **k): assert hasattr(df, "shape")
def spinner(*a, **k): return _Ctx()
def expander(*a, **k): return _Ctx()
def container(*a, **k): return _Ctx()
def empty(*a, **k): return _Ctx()
def download_button(label, data, file_name=None, mime=None, **k): assert isinstance(data, str) and len(data) > 100
def markdown(body, unsafe_allow_html=False, **k):
    CALLS["markdown"] += 1
    assert isinstance(body, str)
    if unsafe_allow_html and "<style>" not in body:
        assert "\n\n" not in body.strip(), "blank line inside an HTML block breaks Streamlit markdown"
def warning(*a, **k): CALLS["warning"] += 1
def error(*a, **k): CALLS["error"] += 1
def metric(label, value, **k): CALLS["metric"] += 1
def plotly_chart(fig, **k): CALLS["plotly_chart"] += 1


def columns(spec, **k):
    n = spec if isinstance(spec, int) else len(spec)
    return [_Ctx() for _ in range(n)]


def tabs(labels): return [_Ctx() for _ in labels]


def slider(label, min_value=None, max_value=None, value=None, step=None, key=None, **k):
    v = _val(key, value if value is not None else min_value)
    assert min_value <= v <= max_value, f"slider '{label}': {v} outside [{min_value}, {max_value}]"
    return v


def number_input(label, value=0.0, key=None, **k): return _val(key, value)
def text_input(label, value="", key=None, **k): return _val(key, value)
def checkbox(label, value=False, key=None, **k): return _val(key, value)


def selectbox(label, options, index=0, key=None, on_change=None, **k):
    v = _val(key, options[index])
    assert v in options, f"selectbox '{label}': {v} not in options"
    return v


def radio(label, options, key=None, **k):
    v = _val(key, options[0])
    assert v in options
    return v


def button(label, key=None, on_click=None, args=(), kwargs=None, **k):
    if key in BUTTONS_TRUE:
        if on_click:
            on_click(*args, **(kwargs or {}))
        return True
    return False


def cache_data(*a, **k):
    if len(a) == 1 and callable(a[0]) and not k:
        return a[0]
    return lambda f: f
