"""Pure drawing rules for Revit view display settings."""

STYLES = {
    1: 'wireframe',
    2: 'hidden',
    3: 'shaded',
    5: 'realistic',
    7: 'consistent',
}


def display_style(surfaces) -> str:
    """Resolve an integer surface code, defaulting to hidden line display."""
    if not isinstance(surfaces, (int, str)):
        return 'hidden'
    try:
        code = int(surfaces)
    except ValueError:
        return 'hidden'
    return STYLES.get(code, 'hidden')


def drawing_rules(style, kind, discipline=None) -> dict:
    """Return display flags, treating unknown kinds as plan views."""
    if style not in STYLES.values():
        style = 'hidden'

    is_3d = kind == '3d'
    occlude = style != 'wireframe' or (not is_3d and discipline == 2)
    return {
        'occlude': occlude,
        'cut_caps': occlude,
        'surface_fills': style != 'wireframe',
        'shaded_faces': is_3d and style in ('shaded', 'realistic', 'consistent'),
    }
