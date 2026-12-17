# iplotWidgets

Qt widgets for IDV components (MINT, ...).

`iplotWidgets` is a set of PySide6 widgets. MINT builds its variable, pulse and module dialogs,
its log console and its chat panel from them; each one can also be used on its own:

- `VariableBrowser`: searches the variables of a data source in a tree and hands the ones picked to
  the application;
- `PulseBrowser`: lists and searches the pulses of a data source, page by page, and hands the ones
  selected to the application;
- `ModuleImporter`: adds, reloads and removes the Python modules available in iplotProcessing
  expressions, and shows the functions each one offers;
- `ConsoleWidget`: shows the log records of the application, filtered by severity;
- `ChatPanel`: a conversation view with an input box; the application provides the answers;
- helpers that size views with the application font and pick colours for light and dark palettes.

## Requirements

- Python >= 3.9 (CI runs on Python 3.11, on Linux and Windows)
- `PySide6 >= 6.9.3, < 6.12` (the only Qt binding used), `iplotDataAccess >= 1.6.0`,
  `iplotProcessing >= 1.3.0`, `iplotLogging >= 1.2.2`. The full list, with test dependencies, is
  in [pyproject.toml](pyproject.toml).
- On Linux, PySide6 needs the EGL library (`libegl1` on Ubuntu, which the CI installs).

## Installation

From PyPI:

```bash
pip install iplotWidgets
```

From source, with test dependencies:

```bash
git clone https://github.com/iplot-viz/iplotwidgets.git
cd iplotwidgets
pip install -e ".[test]"
```

## Package layout

```
iplotWidgets/
├── variableBrowser/   # VariableBrowser, VariableTree, VariableTable; models/: VariableModel
├── pulseBrowser/      # PulseBrowser, PulseTable; models/: PulseTableModel
├── moduleImporter/    # ModuleImporter, ModuleTable, ModuleDescription
├── consoleWidget/     # ConsoleWidget
├── chatPanel/         # ChatPanel, AssistantIcon, assistant_icon
├── sizing.py          # sizes that follow the application font
├── palette.py         # colours for light and dark palettes
└── compat.py          # data source type names across iplotDataAccess releases
```

Only `iplotWidgets.chatPanel` exports its classes. Import the others from their modules, e.g.
`from iplotWidgets.variableBrowser.variableBrowser import VariableBrowser`.

## Quick start

```python
import logging
import sys

from PySide6.QtWidgets import QApplication
from iplotWidgets.consoleWidget.consoleWidget import ConsoleWidget

app = QApplication(sys.argv)          # needed before any widget is created

console = ConsoleWidget()
console.setup_logging()
console.show()

log = logging.getLogger("my.app")
log.warning("Shown: the severity box starts at WARNING")
log.info("Not shown: below the severity chosen")

sys.exit(app.exec())
```

`VariableBrowser`, `PulseBrowser`, `ModuleImporter` and `ConsoleWidget` set their own window
title, size and centred position: they are meant to be shown as windows. `ChatPanel` sets none
of them: the application puts it in a layout, or in a window of its own (see `set_detachable`).

## Widgets that use data sources

`VariableBrowser` and `PulseBrowser` (and `VariableTree`, `PulseTable`) take their data sources
from `iplotDataAccess.appDataAccess.AppDataAccess` when they are created. Initialise it first:

```python
import sys

from PySide6.QtWidgets import QApplication
from iplotDataAccess.appDataAccess import AppDataAccess
from iplotWidgets.variableBrowser.variableBrowser import VariableBrowser

app = QApplication(sys.argv)

if not AppDataAccess.initialize("mydatasources.cfg"):
    sys.exit("No data source could be loaded")

browser = VariableBrowser()
browser.cmd_finish.connect(print)     # a pandas DataFrame with columns DS, Variable, Type
browser.show()

sys.exit(app.exec())
```

`mydatasources.cfg` is the data sources file of iplotDataAccess (JSON), for example a folder of
CSV files:

```json
{
    "local_csv": {"type": "CSV", "path": "/path/to/csv/folder", "default": true}
}
```

The data source box lists the connected data sources, with the default one selected.

## Configuration

`iplotWidgets` reads no environment variable itself. Those of its dependencies apply:

| Variable                | Read by         | Meaning                                                                 |
|-------------------------|-----------------|-------------------------------------------------------------------------|
| `IPLOT_SOURCES_CONFIG`  | iplotDataAccess | Data sources file read by `AppDataAccess.initialize()` when it is given none, or one that cannot be opened; the last fallback is `mydatasources.cfg` in the current folder. |
| `IPLOT_PMODULE_PATH`    | iplotProcessing | Folder of `default_modules.json`, the modules that `ModuleImporter` lists and saves. |
| `IPLOT_LOG_PATH`, `IPLOT_LOG_LEVEL`, ... | iplotLogging | Log file and level of the widgets' loggers.           |

See the READMEs of [iplotProcessing](https://github.com/iplot-viz/iplotprocessing) and
[iplotLogging](https://github.com/iplot-viz/iplotlogging).

## Using the widgets

### VariableBrowser

- The search runs on Enter or **Search**, with `contains`, `startsWith` or `endsWith`; `*` and `?`
  are wildcards. For a `CODAC_UDA` source, `variable/field` searches that field only. With fewer
  than 3 characters in the box, the tree shows all the variables again.
- **Synoptic variables** is shown only for data sources with controls metadata. The search then
  filters locally on the name, the description and the unit: `[K]` keeps the variables in K, and a
  word in capitals is matched as written.
- A double-click expands the whole branch. In a `CODAC_UDA` tree it opens one level only, because
  each level is read from the server when it is opened; the synoptic tree, already loaded,
  expands whole.
- **Add to list** copies the variables selected in the tree to the list on the right; the rows
  of the list can be dragged to another widget.
- `cmd_finish` sends a DataFrame with columns `DS`, `Variable`, `Type`: **Add to main table** sends
  the variables selected in the tree, **Flush & Add to main table** sends the list and empties it.

### PulseBrowser

- `PulseBrowser()` always returns the same instance, shared by every part of the application.
- **Add to MINT** sends the pulses selected, as a list, through the signal chosen by `flag`, which
  the application sets before showing the browser: `"table"` → `cmd_finish`; `"button"`,
  `"time_range"`, `"pulse_id"` → `srch_finish`. With any other value (default `""`) nothing is
  sent.
- A pulse is the value of the first column of the data source; for an `IMAS` source, the
  `imas_uri` column when there is one (with `cache_mode=none` added to UDA URIs).
- `set_update_mode(True)` shows **Update Pulse** instead of **Add to MINT**; it sends the pulse
  of the first row selected through `update_finish`.
- `set_selected_pulses(pulses)` marks the pulses already in use, in a `Selected` column.
  `set_selected_pulses_provider(callable)` registers a function that returns them; it is called
  each time the browser is shown.
- `set_selection_mode(single, require_timestamps=False)` allows a single row; with
  `require_timestamps=True`, `IMAS` sources are disabled in the data source box.
- **Started between** keeps the pulses that started in a time window (UTC). It is enabled when
  the data source gives a `Time From` column.
- Pages of 20, 50 or 100 rows. Ctrl+C copies the cells selected as tab-separated text.

### ModuleImporter

- Lists the modules of the iplotProcessing `Parser`; the default ones are shaded and cannot be
  reloaded or removed.
- **Add** imports the module typed (e.g. `mytools`, `scipy.*`, `numpy as np`) and saves it in
  the configuration. **Reload selected module** imports a module again after its files changed.
- **Clear selected module** removes the selected modules; **Clear all modules** goes back to the
  default ones.
- The right pane shows the functions of the selected module, with their docstrings. Only modules
  already loaded are described.
- If iplotProcessing cannot write its `default_modules.json`, an error box opens when the widget
  is created: set `IPLOT_PMODULE_PATH` to a folder you can write to.

### ConsoleWidget

- `setup_logging()` adds the console as a handler of the root logger, and sets the root logger
  level to `DEBUG`. The **Severity Level** box (default `WARNING`) chooses what is shown.
- Records logged in other threads are shown too.
- `show_console()` shows the window, restores it if minimised and raises it.

### ChatPanel

The panel does not answer, and does not add what the user typed: the application does both.

```python
import sys

from PySide6.QtWidgets import QApplication
from iplotWidgets.chatPanel import ChatPanel

app = QApplication(sys.argv)
panel = ChatPanel(title="Echo")

def answer(text):
    panel.add_user_message(text)
    panel.add_assistant_message(f"You wrote: {text}")

panel.messageSubmitted.connect(answer)
panel.show()

sys.exit(app.exec())
```

| Method or signal                                    | Description                                                        |
|-----------------------------------------------------|--------------------------------------------------------------------|
| `messageSubmitted(str)`                             | The user sent a message: Enter (Shift+Enter for a new line), the send button or a suggestion. |
| `add_user_message(text)`, `add_assistant_message(text)` | Add a message; returns its id.                                  |
| `add_card(title, lines=(), actions=(), options=(), detail='', detail_label='Details')` | Add a card with lines, check boxes `(key, label, checked)` and buttons `(key, label)`; returns its id. |
| `cardActionTriggered(int, str, list)`               | A card button was pressed: card id, button key, keys of the boxes checked. |
| `set_card_state(card_id, enabled=None, note=None)`  | Enable only the buttons whose keys are in `enabled`; show a note.  |
| `set_busy(busy, text='')`, `stopRequested`          | Working row and Stop button (or Esc), which emits `stopRequested`. |
| `set_progress(text)`, `set_status(text)`            | Show what the application is doing; `''` hides it.                 |
| `set_suggestions(texts, anytime=False)`             | Buttons that send their text, shown while the conversation is empty unless `anytime`. |
| `set_attachable(name_filter)`, `fileAttached(str)`  | Accept files of a name filter, e.g. `"Tables (*.csv *.xlsx)"`, by a button or a drop. |
| `set_attachment(text)`, `attachmentRemoved`         | Show the file attached above the input box, with a button to leave it out. |
| `set_detachable(True)`, `detachRequested(bool)`, `set_detached(bool)` | Button asking the application to move the panel to a window of its own, and back. |
| `closeRequested`                                    | The close button hid the panel.                                    |
| `emptySubmitted`                                    | Enter with nothing typed.                                          |
| `set_title`, `set_placeholder`, `set_input_enabled`, `clear`, `message_count` | Title, input hint, input on/off, remove all messages, count. |

The colours come from the palette of the application, light or dark.

## API reference

Module paths are relative to `iplotWidgets`.

| Name                                   | Module                              | Description                                                   |
|----------------------------------------|-------------------------------------|---------------------------------------------------------------|
| `VariableBrowser`                      | `variableBrowser.variableBrowser`   | Variable search window; signal `cmd_finish(DataFrame)`.       |
| `VariableTree`                         | `variableBrowser.variableTree`      | Tree of the variables, one model per data source.             |
| `VariableTable`, `COLUMNS`             | `variableBrowser.variableTable`     | The list of variables picked; `get_variables_df()`, `clear_table()`. |
| `VariableModel`                        | `variableBrowser.models.mtJsonModel`| Tree model of the variables of a data source.                 |
| `PulseBrowser`                         | `pulseBrowser.pulseBrowser`         | Pulse search window (single instance); signals `cmd_finish(list)`, `srch_finish(list)`, `update_finish(object)`. |
| `PulseTable`                           | `pulseBrowser.PulseTable`           | Table of the pulses, one model per data source.               |
| `PulseTableModel`                      | `pulseBrowser.models.PulseTableModel` | Paged model of the pulses DataFrame of a data source; most recent first when it has a time column. |
| `ModuleImporter`                       | `moduleImporter.moduleImporter`     | Window to add, reload and remove the modules of expressions.  |
| `ModuleTable`                          | `moduleImporter.moduleTable`        | Table of the modules, the default ones shaded.                |
| `ModuleDescription`                    | `moduleImporter.moduleDescription`  | Text browser with the functions of a loaded module.           |
| `ConsoleWidget`                        | `consoleWidget.consoleWidget`       | Log console; `setup_logging()`, `show_console()`, `clear_console()`. |
| `ChatPanel`                            | `chatPanel`                         | Conversation view and input box (see above).                  |
| `AssistantIcon`, `assistant_icon(color, size=24)` | `chatPanel`              | The panel's mark: a widget whose stars twinkle while `set_active(True)`, and a `QIcon`. |
| `FontScaledView`                       | `sizing`                            | Mixin for item views: row heights and column widths (`COLUMN_WIDTHS`) follow the font. Put it before the Qt class; call `apply_font_metrics()` after `setModel`. |
| `clamp_to_screen(widget, width, height)` | `sizing`                          | Resizes a window to `width` x `height`, or to 90 % of its screen when that is smaller. |
| `scaled_px(widget, pixels)`, `font_scale(widget)` | `sizing`                 | `font_scale`: how much the widget's font has grown over the platform font; `scaled_px`: `pixels` times that. |
| `row_height(widget, factor=1.6)`       | `sizing`                            | A row height that fits the widget's font.                     |
| `is_dark(palette=None)`, `blend(a, b, t)` | `palette`                        | Whether a palette is dark; a colour between two others.       |
| `DS_IMAS_TYPE`, `DS_PYUDA_TYPE`        | `compat`                            | Data source type names, also with older iplotDataAccess releases. |

The package version is available as `iplotWidgets.__version__`.

## Running the tests

```bash
pip install -e ".[test]"
export QT_QPA_PLATFORM=offscreen     # no display needed, as in the CI
pytest --cov=iplotWidgets
```

The widgets that need data sources are tested against a stub of `AppDataAccess.da` (see
[tests/conftest.py](tests/conftest.py)), so no data sources file is needed. `iplotLogging` writes
its log file under `~/.local/1Dtool/logs` by default; set `IPLOT_LOG_PATH` to write it elsewhere.

## Contributing

1. Fork the repository.
2. Create your feature branch: `git checkout -b my-new-feature`
3. Commit your changes: `git commit -am 'Add some feature'`
4. Push to the branch: `git push origin my-new-feature`
5. Open a pull request against `develop`.

## License

MIT
