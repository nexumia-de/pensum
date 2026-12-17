"""A journey's banner as a card (#123): its words left-aligned and
wrapped, and one or two flat buttons at the end. The same look as the
growing card around it, lighter than a full-width `AdwBanner` with
centred bold text, which pushed the content down on the phone."""
from gi.repository import Gtk


def banner_box(text, *choices):
    """A banner with up to two text buttons, each (label, on_click)."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                  css_classes=["card", "pensum-journey-banner"])
    label = Gtk.Label(label=text, xalign=0, wrap=True, margin_top=12, margin_start=12,
                      margin_end=12)
    box.append(label)
    if not choices:
        label.set_margin_bottom(12)
    row = Gtk.Box(spacing=6, halign=Gtk.Align.END, margin_bottom=6, margin_end=6)
    for name, on_click in choices:
        button = Gtk.Button(label=name, css_classes=["flat"])
        button.set_size_request(-1, 44)
        button.connect("clicked", lambda *_a, c=on_click: c())
        row.append(button)
    if choices:
        box.append(row)
    box.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return box
