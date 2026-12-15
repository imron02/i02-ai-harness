"""Interactive and numbered prompts for selecting skills."""

from pathlib import Path
import re
import sys

CHECKOUT = Path(__file__).resolve().parent.parent


def _is_terminal():
    return sys.stdin.isatty() and sys.stdout.isatty()


def _radio(title, choices, default=0):
    if _is_terminal():
        return _interactive_radio(title, choices, default)
    print(title)
    for index, choice in enumerate(choices, 1):
        print(f"  ( ) {index}) {choice}")
    while True:
        print(f"Choose [1-{len(choices)}]:")
        answer = input().strip()
        try:
            selection = int(answer)
        except ValueError:
            selection = 0
        if 1 <= selection <= len(choices):
            return choices[selection - 1]
        print("Choose a listed number.")


def _checkbox(title, choices):
    if _is_terminal():
        return _interactive_checkbox(title, choices)
    print(title)
    for index, choice in enumerate(choices, 1):
        print(f"  [ ] {index}) {choice}")
    print("Enter numbers separated by commas. Enter 'all' for all.")
    while True:
        print("Skills:")
        answer = input().strip().lower()
        if answer == "all":
            return list(choices)
        try:
            selected = sorted({int(value.strip()) for value in answer.split(",") if value.strip()})
        except ValueError:
            selected = []
        if selected and all(1 <= index <= len(choices) for index in selected):
            return [choices[index - 1] for index in selected]
        print("Choose one or more listed numbers, or 'all'.")


def _filter_skills(choices, query):
    query = query.casefold()
    return [name for name in choices if query in name.casefold()]


def _picker_key(selected, choices, visible, cursor, key):
    selected = set(selected)
    if key == 1:  # Ctrl+A: select all, or clear when all are selected.
        return set() if len(selected) == len(choices) else set(choices)
    if key == ord(" ") and 0 <= cursor < len(visible):
        name = visible[cursor]
        if name is None:  # The Select All row.
            return set() if len(selected) == len(choices) else set(choices)
        selected.symmetric_difference_update({name})
    return selected


def _interactive_radio(title, choices, default=0):
    try:
        from prompt_toolkit import Application
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout, Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
    except ImportError as error:
        raise ValueError(
            "Interactive prompts require prompt-toolkit; "
            "install it with `python -m pip install -r requirements.txt`."
        ) from error

    cursor = default
    bindings = KeyBindings()

    @bindings.add("up")
    def up(event):
        nonlocal cursor
        cursor = max(0, cursor - 1)

    @bindings.add("down")
    def down(event):
        nonlocal cursor
        cursor = min(len(choices) - 1, cursor + 1)

    @bindings.add("enter")
    def accept(event):
        event.app.exit(result=choices[cursor])

    @bindings.add("c-c")
    def cancel(event):
        event.app.exit(exception=KeyboardInterrupt)

    def render():
        fragments = [("class:title", f"◆  {title}\n"),
                     ("class:muted", "│  ↑↓ move, enter confirm, ctrl+c cancel\n")]
        for index, choice in enumerate(choices):
            fragments.append(("class:accent" if index == cursor else "class:muted",
                              f"│ {'›' if index == cursor else ' '} {'●' if index == cursor else '○'} "))
            fragments.append(("class:title" if index == cursor else "", choice + "\n"))
        fragments.append(("class:muted", "└"))
        return fragments

    return Application(
        layout=Layout(Window(FormattedTextControl(render), height=len(choices) + 3)),
        key_bindings=bindings,
        style=Style.from_dict({"title": "bold", "accent": "fg:#8ec7bd", "muted": "fg:#888888"}),
        full_screen=False,
    ).run()


def _description_panel(render):
    from prompt_toolkit.layout import Dimension, Window
    from prompt_toolkit.layout.controls import FormattedTextControl

    return Window(FormattedTextControl(text=render), height=Dimension(min=2), wrap_lines=True)


def _interactive_checkbox(title, choices):
    try:
        from prompt_toolkit import Application
        from prompt_toolkit.buffer import Buffer
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Dimension, Layout
        from prompt_toolkit.layout.containers import HSplit, VSplit, Window
        from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
        from prompt_toolkit.styles import Style
    except ImportError as error:
        raise ValueError(
            "The interactive skill picker requires prompt-toolkit; "
            "install it with `python3 -m pip install -r requirements.txt`."
        ) from error

    selected = set()
    cursor = 0
    offset = 0
    search = Buffer()
    result = []

    def visible_items():
        return [None, *_filter_skills(choices, search.text)]

    def list_rows():
        size = app.output.get_size()
        description_height = description_panel.preferred_height(
            max(1, size.columns - 2), max(2, size.rows - 9)
        ).preferred
        return max(1, min(20, size.rows - 12 - max(0, description_height - 2)))

    def move_cursor(delta):
        nonlocal cursor, offset
        count = len(visible_items())
        cursor = min(max(cursor + delta, 0), count - 1)
        rows = list_rows()
        if cursor < offset:
            offset = cursor
        elif cursor >= offset + rows:
            offset = cursor - rows + 1
        app.invalidate()

    def render_list():
        visible = visible_items()
        rows = list_rows()
        start = min(offset, max(0, len(visible) - rows))
        shown = visible[start:start + rows]
        fragments = []
        for index, name in enumerate(shown, start):
            focused = index == cursor
            if name is None:
                all_selected = len(selected) == len(choices)
                label = f"Select All ({len(selected)}/{len(choices)})"
                marker = "◉" if all_selected else "○"
            else:
                marker = "◉" if name in selected else "○"
                label = name
            fragments.append(("class:cursor" if focused else "", "› " if focused else "  "))
            fragments.append(("class:selected" if marker == "◉" else "class:muted", marker + " "))
            fragments.append(("class:cursor" if focused else "", label + "\n"))
            if name is None:
                fragments.append(("class:muted", "  " + "─" * max(1, min(56, app.output.get_size().columns - 8)) + "\n"))
        if start + len(shown) < len(visible):
            fragments.append(("class:muted", f"  ↓ {len(visible) - start - len(shown)} more\n"))
        return fragments

    def render_description():
        visible = visible_items()
        if len(visible) == 1 and search.text:
            description = "No matching skills."
        elif cursor == 0:
            description = f"Select or clear all {len(choices)} skills."
        else:
            name = visible[cursor]
            description = _skill_description(name) or "No description available."
        return [("class:muted", "Description\n"), ("", description)]

    def accept():
        result.extend(name for name in choices if name in selected)
        app.exit()

    key_bindings = KeyBindings()

    @key_bindings.add("up")
    def _up(event):
        move_cursor(-1)

    @key_bindings.add("down")
    def _down(event):
        move_cursor(1)

    @key_bindings.add("c-a")
    def _select_all(event):
        nonlocal selected
        selected = _picker_key(selected, choices, visible_items(), cursor, 1)
        event.app.invalidate()

    @key_bindings.add(" ")
    def _toggle(event):
        nonlocal selected
        selected = _picker_key(selected, choices, visible_items(), cursor, ord(" "))
        event.app.invalidate()

    @key_bindings.add("enter")
    def _enter(event):
        accept()

    @key_bindings.add("c-c")
    def _cancel(event):
        event.app.exit(exception=KeyboardInterrupt)

    def _search_changed(buffer):
        nonlocal cursor, offset
        cursor = offset = 0
        app.invalidate()

    search.on_text_changed += _search_changed
    search_control = BufferControl(buffer=search)
    description_panel = _description_panel(render_description)
    app = Application(
        layout=Layout(HSplit([
            Window(FormattedTextControl(text=lambda: [("class:muted", f"◇ Found {len(choices)} skills\n")]),
                   height=1),
            Window(FormattedTextControl(text=lambda: [("class:title", f"◆ {title}\n")]), height=1),
            VSplit([
                Window(FormattedTextControl(text="│ "), width=2, style="class:muted"),
                HSplit([
                    VSplit([
                        Window(FormattedTextControl(text="Search: "), width=8, style="class:muted"),
                        Window(content=search_control),
                    ], height=1),
                    Window(FormattedTextControl(
                        text="↑↓ move, space select, ctrl+a select all, enter confirm"),
                        height=1, style="class:muted"),
                    Window(height=1, char=" "),
                    Window(FormattedTextControl(text=render_list),
                           height=Dimension(min=1, preferred=min(len(choices) + 2, 22), max=22)),
                    Window(height=1, char=" "),
                    description_panel,
                ]),
            ]),
            Window(FormattedTextControl(text="└"), height=1, style="class:muted"),
        ]), focused_element=search_control), key_bindings=key_bindings,
        style=Style.from_dict({
            "title": "bold",
            "cursor": "bold underline",
            "selected": "fg:#8ec7bd",
            "muted": "fg:#888888",
        }),
        full_screen=False,
    )
    app.run()
    return result


def _skill_description(name):
    candidates = (
        CHECKOUT / "skills" / name / "SKILL.md",
        Path.home() / ".agents" / "skills" / name / "SKILL.md",
    )
    for definition in candidates:
        if definition.is_symlink() or not definition.is_file():
            continue
        try:
            document = definition.read_text(encoding="utf-8")
        except OSError:
            continue
        header = re.match(r"^---\n(.*?)\n---(?:\n|$)", document, re.S)
        if header:
            match = re.search(r"^description:[ \t]*(.+)$", header[1], re.M)
            if match:
                return match[1].strip().strip("'\"")
    return None


