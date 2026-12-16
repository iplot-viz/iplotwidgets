# Description: Behavioural tests for VariableBrowser search + glob translation.

import pytest

from iplotDataAccess.dataSource import DS_CODAC_TYPE
from iplotWidgets.variableBrowser.variableBrowser import VariableBrowser


class VariableBrowserConstructionTest:
    """The widget reads from ``AppDataAccess.da`` at construction time.
    Just making it instantiate cleanly catches regressions in the data
    source enumeration, the splitter wiring or the searchbar signal
    connections."""

    def test_constructor_runs_with_a_mock_data_access(self, qapp, app_data_access):
        browser = VariableBrowser()
        assert browser.searchbar is not None
        assert browser.tree is not None
        assert browser.tableView is not None
        assert browser.sources_combo.count() == 1

    def test_get_current_source_returns_combo_user_data(self, qapp, app_data_access,
                                                         mock_data_source):
        browser = VariableBrowser()
        assert browser.get_current_source() is mock_data_source

    def test_the_search_row_keeps_its_height_when_the_panel_grows(self, qapp,
                                                                  app_data_access):
        """A widget left on the default size policy in the search row makes the
        row share the free space with the tree, which then loses half the panel."""
        browser = VariableBrowser()
        browser.resize(900, 800)
        browser.show()
        qapp.processEvents()
        browser.layout().activate()
        assert browser.layout().itemAt(0).geometry().height() < browser.height() // 4


@pytest.fixture
def fast_browser(qapp, app_data_access, monkeypatch):
    """A VariableBrowser with ``time.sleep`` patched out.

    The search and refresh flows insert several ``time.sleep(0.4)`` waits
    purely so the user can read the progress bar text. Bypassing them
    keeps the suite under a second per test without changing semantics.
    """
    import iplotWidgets.variableBrowser.variableBrowser as vb_module
    monkeypatch.setattr(vb_module.time, 'sleep', lambda *a, **k: None)
    browser = VariableBrowser()
    yield browser
    browser.deleteLater()


class SearchFlowTest:
    """``search`` is the long try/except block that drives the UDA query.
    Without testing it we'd miss regressions in: empty-text early return,
    progress bar state transitions on success / empty / error, glob
    translation, CODAC field syntax, and the model swap to ``SEARCH``."""

    def test_empty_text_does_not_call_data_source(self, fast_browser, mock_data_source):
        """Same guarantee as the pulse browser's empty search — keeps us
        from ever firing a wildcard query against the server by mistake."""
        called = []
        mock_data_source.get_var_dict = lambda **kw: called.append(kw) or {}
        fast_browser.searchbar.setText("")
        fast_browser.search()
        assert called == []

    def test_search_with_results_populates_search_model(self, fast_browser,
                                                         mock_data_source):
        mock_data_source.get_var_dict = lambda **kw: {'matched_var': ''}
        fast_browser.searchbar.setText("matched")
        fast_browser.type_search.setCurrentText("contains")
        fast_browser.search()

        # The 'SEARCH' model is the one populated by search() — the per-source
        # model stays untouched.
        search_model = fast_browser.tree.models['SEARCH']
        assert search_model.rowCount() > 0

    def test_search_reports_the_number_of_variables_found(self, fast_browser,
                                                          mock_data_source):
        mock_data_source.get_var_dict = lambda **kw: {'A': {'A-X:V1': '', 'A-Y:V2': ''}, 'B:V3': ''}
        fast_browser.searchbar.setText("var")
        fast_browser.search()
        assert fast_browser.result_label.text() == '3 entries found'

    def test_search_without_results_reports_zero(self, fast_browser, mock_data_source):
        mock_data_source.get_var_dict = lambda **kw: {}
        fast_browser.searchbar.setText("nothing")
        fast_browser.search()
        assert fast_browser.result_label.text() == '0 entries found'

    def test_editing_the_text_clears_the_count(self, fast_browser, mock_data_source):
        mock_data_source.get_var_dict = lambda **kw: {'matched_var': ''}
        fast_browser.searchbar.setText("matched")
        fast_browser.search()
        fast_browser.searchbar.setText("matched_")
        assert fast_browser.result_label.text() == ''

    def test_search_with_no_results_loads_empty_document(self, fast_browser,
                                                          mock_data_source):
        mock_data_source.get_var_dict = lambda **kw: {}
        fast_browser.searchbar.setText("nothing")
        fast_browser.search()

        search_model = fast_browser.tree.models['SEARCH']
        assert search_model.rowCount() == 0

    def test_search_swallows_data_source_exceptions(self, fast_browser,
                                                      mock_data_source):
        """A network blip from UDA must not crash the dialog; the user
        sees an error in the progress bar and the search button comes
        back enabled so they can retry."""
        def raise_timeout(**kw):
            raise TimeoutError("server unavailable")

        mock_data_source.get_var_dict = raise_timeout
        fast_browser.searchbar.setText("EC*")
        # Should not propagate.
        fast_browser.search()
        assert fast_browser.search_btn.isEnabled()

    def test_search_re_enables_button_after_completion(self, fast_browser,
                                                        mock_data_source):
        mock_data_source.get_var_dict = lambda **kw: {'x': ''}
        fast_browser.searchbar.setText("anything")
        fast_browser.search()
        assert fast_browser.search_btn.isEnabled()

    def test_search_translates_glob_wildcards_into_regex(self, fast_browser,
                                                          mock_data_source):
        # ``EC*`` must reach the data source as ``.*EC.*.*`` (contains-mode)
        # and not as the raw glob — otherwise UDA receives a regex that
        # matches anything containing 'E'.
        captured = {}
        mock_data_source.get_var_dict = lambda **kw: captured.update(kw) or {}
        fast_browser.type_search.setCurrentText("contains")
        fast_browser.searchbar.setText("EC*")
        fast_browser.search()
        assert captured["pattern"] == ".*EC.*.*"
        assert "field" not in captured

    def test_search_escapes_regex_metacharacters(self, fast_browser,
                                                  mock_data_source):
        # A literal dot in the user input must be escaped so it does not
        # become 'any character' in the regex passed to the data source.
        captured = {}
        mock_data_source.get_var_dict = lambda **kw: captured.update(kw) or {}
        fast_browser.type_search.setCurrentText("startsWith")
        fast_browser.searchbar.setText("a.b")
        fast_browser.search()
        assert captured["pattern"] == r"a\.b.*"

    def test_search_splits_codac_field_syntax(self, fast_browser, mock_data_source):
        # ``VAR/field`` on a CODAC source must split into pattern + field
        # kwarg; on non-CODAC sources the slash is passed through verbatim.
        mock_data_source.source_type = DS_CODAC_TYPE
        captured = {}
        mock_data_source.get_var_dict = lambda **kw: captured.update(kw) or {}
        fast_browser.type_search.setCurrentText("contains")
        fast_browser.searchbar.setText("VAR/field")
        fast_browser.search()
        assert captured["pattern"] == ".*VAR.*"
        assert captured["field"] == "field"

    def test_search_non_codac_does_not_split_on_slash(self, fast_browser,
                                                       mock_data_source):
        captured = {}
        mock_data_source.get_var_dict = lambda **kw: captured.update(kw) or {}
        fast_browser.type_search.setCurrentText("contains")
        fast_browser.searchbar.setText("VAR/field")
        fast_browser.search()
        assert captured["pattern"] == ".*VAR/field.*"
        assert "field" not in captured


class UpdateDisplayTest:
    """The searchbar fires ``textChanged`` on every keystroke; with fewer
    than three characters the dialog reverts to the per-source model
    instead of triggering an expensive search. Pinning that threshold
    avoids accidental network thrashing if it's tweaked later."""

    def test_short_text_reverts_to_data_source_model(self, fast_browser,
                                                      mock_data_source):
        # Switch to SEARCH first.
        fast_browser.tree.set_model('SEARCH')
        fast_browser.searchbar.setText("ab")
        fast_browser.update_display()
        # Back to per-source model.
        assert fast_browser.tree.model() is fast_browser.tree.models[mock_data_source.name]


class RefreshFlowTest:
    """Refresh re-pulls the variable tree from the data source. The
    progress bar disables / re-enables the button and the model gets
    the new document; on error the button comes back so the user can
    retry."""

    def test_refresh_loads_data_source_document_into_model(self, fast_browser,
                                                            mock_data_source):
        mock_data_source.get_cbs_dict = lambda **kw: {'sensor_a': '', 'sensor_b': ''}
        fast_browser.refresh()
        assert fast_browser.tree.models[mock_data_source.name].rowCount() == 2

    def test_refresh_swallows_exception_and_re_enables_button(self, fast_browser,
                                                                mock_data_source):
        def raise_err(**kw):
            raise RuntimeError("boom")
        mock_data_source.get_cbs_dict = raise_err
        fast_browser.refresh()
        assert fast_browser.refresh_btn.isEnabled()


class AddToTableTest:
    """``add_to_table`` and ``add_to_main_table`` walk the tree
    selection. They must skip folders (only leaves are addable) and
    must dedupe so a user double-adding doesn't end up with the same
    row twice."""

    def test_finish_emits_signal_and_clears_table(self, fast_browser,
                                                    mock_data_source):
        captured = []
        fast_browser.cmd_finish.connect(lambda df: captured.append(df))
        fast_browser.tableView.model.add_row(['csv', 'temp'])
        fast_browser.finish()
        assert len(captured) == 1
        assert fast_browser.tableView.model.rowCount() == 0

    @staticmethod
    def _select_found(browser, source, fields: dict):
        """Search a CODAC source whose variables have the fields given, and select all it finds."""
        from PySide6.QtCore import QItemSelectionModel
        source.source_type = DS_CODAC_TYPE
        source.get_var_dict = lambda **kw: {name: '' for name in fields}
        source.get_var_fields = lambda variable: fields[variable]
        browser.type_search.setCurrentText("contains")
        browser.searchbar.setText("VAR")
        browser.search()
        model = browser.tree.model()
        for row in range(model.rowCount()):
            browser.tree.selectionModel().select(model.index(row, 0), QItemSelectionModel.SelectionFlag.Select)

    @pytest.mark.parametrize('through_the_list', [False, True])
    def test_the_variables_added_tell_their_data_type(self, fast_browser, mock_data_source, through_the_list):
        def _field(data_type):
            return {'type': data_type, 'units': '', 'description': '', 'dimensionality': [1]}
        waveform = {name: _field('INT32') for name in
                    ('secs', 'nanosecs', 'severity_id', 'status_id', 'payload_len', 'payload_offset')}
        captured = []
        fast_browser.cmd_finish.connect(captured.append)
        self._select_found(fast_browser, mock_data_source,
                           {'VAR-WF': waveform, 'VAR-TC0': {'value': _field('DOUBLE')}})
        if through_the_list:
            fast_browser.add_to_table()
            fast_browser.finish()
        else:
            fast_browser.add_to_main_table()

        assert sorted(map(tuple, captured[0][['Variable', 'Type']].values.tolist())) == [
            ('VAR-TC0', 'DOUBLE'), ('VAR-WF', 'WAVEFORM')]


HMI_VARS = {
    'VAR-A:FT01': {'description': 'Coolant flow', 'units': 'm3/s', 'type': 'float'},
    'VAR-B:TT01': {'description': 'Magnet temperature', 'units': 'K', 'type': 'float'},
    'VAR-C:CT01': {'description': 'Coil current', 'units': 'kA', 'type': 'float'},
    'VAR-K:PT01': {'description': 'Tank pressure', 'units': 'bar', 'type': 'float'},
}


@pytest.fixture
def hmi_browser(qapp, app_data_access, mock_data_source, monkeypatch):
    """A VariableBrowser whose data source has a controls metadata server."""
    import iplotWidgets.variableBrowser.variableBrowser as vb_module
    monkeypatch.setattr(vb_module.time, 'sleep', lambda *a, **k: None)
    mock_data_source.controls_metadata = 'http://meta-host:3000'
    mock_data_source.get_hmi_var_dict = lambda refresh=False: dict(HMI_VARS)
    browser = VariableBrowser()
    yield browser
    browser.deleteLater()


class HmiVariablesTest:
    """The 'Synoptic variables' check box drives the controls metadata
    (HMI) mode: it only appears for sources with a controlsmetadata
    server, replaces the tree with the REST-provided variable list, and
    switches the search to a local one that also matches description
    and unit. None of it may fire per-variable server lookups."""

    def test_checkbox_hidden_without_metadata_server(self, fast_browser):
        assert fast_browser.hmi_check.isHidden()

    def test_checkbox_shown_with_metadata_server(self, hmi_browser):
        assert not hmi_browser.hmi_check.isHidden()

    def test_toggle_loads_hmi_model_with_metadata(self, hmi_browser, mock_data_source):
        lookups = []
        mock_data_source.get_var_fields = lambda variable: lookups.append(variable)
        hmi_browser.hmi_check.setChecked(True)

        model = hmi_browser.tree.model()
        assert model is hmi_browser.tree.models[f'{mock_data_source.name}:HMI']
        leaves = {item.key: item for item in model.root_item.children}
        assert set(leaves) == set(HMI_VARS)
        assert leaves['VAR-A:FT01'].unit == 'm3/s'
        assert leaves['VAR-A:FT01'].description == 'Coolant flow'
        assert leaves['VAR-A:FT01'].data_type == 'float'
        assert lookups == []

    def test_hmi_search_matches_description(self, hmi_browser, mock_data_source):
        queries = []
        mock_data_source.get_var_dict = lambda **kw: queries.append(kw) or {}
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.searchbar.setText('temperature')
        hmi_browser.type_search.setCurrentText('contains')
        hmi_browser.search()

        search_model = hmi_browser.tree.models['SEARCH']
        assert [item.key for item in search_model.root_item.children] == ['VAR-B:TT01']
        assert queries == []

    def test_hmi_search_matches_unit(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.searchbar.setText('m3')
        hmi_browser.type_search.setCurrentText('contains')
        hmi_browser.search()

        search_model = hmi_browser.tree.models['SEARCH']
        assert [item.key for item in search_model.root_item.children] == ['VAR-A:FT01']

    def test_hmi_search_still_matches_the_name(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.searchbar.setText('VAR-A*')
        hmi_browser.type_search.setCurrentText('contains')
        hmi_browser.search()

        search_model = hmi_browser.tree.models['SEARCH']
        assert [item.key for item in search_model.root_item.children] == ['VAR-A:FT01']

    def test_bracketed_search_selects_by_unit_only(self, hmi_browser):
        # "[K]" means every variable measured in kelvin: neither the K in the
        # name of VAR-K nor the k of the kA unit may answer, whatever the
        # match mode says.
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.searchbar.setText('[K]')
        hmi_browser.type_search.setCurrentText('contains')
        hmi_browser.search()

        search_model = hmi_browser.tree.models['SEARCH']
        assert [item.key for item in search_model.root_item.children] == ['VAR-B:TT01']

    def test_bracketed_search_accepts_wildcards(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.searchbar.setText('[k*]')
        hmi_browser.type_search.setCurrentText('startsWith')
        hmi_browser.search()

        search_model = hmi_browser.tree.models['SEARCH']
        assert ([item.key for item in search_model.root_item.children]
                == ['VAR-B:TT01', 'VAR-C:CT01'])

    def test_bracketed_unit_combines_with_free_text(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.type_search.setCurrentText('contains')
        for text in ('[kA] current', 'current [kA]'):
            hmi_browser.searchbar.setText(text)
            hmi_browser.search()
            search_model = hmi_browser.tree.models['SEARCH']
            assert [item.key for item in search_model.root_item.children] == ['VAR-C:CT01'], text
            assert hmi_browser.result_label.text() == '1 entry found'

    def test_bracketed_unit_and_free_text_must_both_match(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.searchbar.setText('[K] current')
        hmi_browser.type_search.setCurrentText('contains')
        hmi_browser.search()
        assert hmi_browser.tree.models['SEARCH'].root_item.children == []
        assert hmi_browser.result_label.text() == '0 entries found'

    def _found(self, browser, text):
        browser.searchbar.setText(text)
        browser.search()
        return [item.key for item in browser.tree.models['SEARCH'].root_item.children]

    def test_several_words_find_the_variables_that_have_them_all(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.type_search.setCurrentText('contains')

        assert self._found(hmi_browser, 'temperature magnet') == ['VAR-B:TT01']
        assert self._found(hmi_browser, 'magnet  current') == []

    def test_one_word_can_be_in_the_name_and_another_in_the_description(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.type_search.setCurrentText('contains')

        assert self._found(hmi_browser, 'pressure VAR-K') == ['VAR-K:PT01']

    def test_several_words_combine_with_a_unit(self, hmi_browser):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.type_search.setCurrentText('contains')

        assert self._found(hmi_browser, 'pressure tank [bar]') == ['VAR-K:PT01']
        assert self._found(hmi_browser, 'pressure tank [K]') == []

    def test_a_word_in_capitals_is_matched_as_written(self, hmi_browser, mock_data_source):
        # "VAC" stands for the vacuum system and must not pick up a mere
        # "vacuum", while an acronym written in a description is still found.
        mass_flows = {'VAC-PP01:FT01': 'Mass flow reading',
                      'MAG-CB01:FT01': 'HTSCL mass flow to the vacuum vessel'}
        mock_data_source.get_hmi_var_dict = lambda refresh=False: {
            name: {'description': description, 'units': 'g/s', 'type': 'float'}
            for name, description in mass_flows.items()}
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.type_search.setCurrentText('contains')

        assert self._found(hmi_browser, 'mass flow VAC') == ['VAC-PP01:FT01']
        assert self._found(hmi_browser, 'mass flow vac') == ['MAG-CB01:FT01', 'VAC-PP01:FT01']
        assert self._found(hmi_browser, 'HTSCL') == ['MAG-CB01:FT01']
        assert self._found(hmi_browser, 'Vacuum') == ['MAG-CB01:FT01']

    def test_uncheck_returns_to_source_model(self, hmi_browser, mock_data_source):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.hmi_check.setChecked(False)
        assert hmi_browser.tree.model() is hmi_browser.tree.models[mock_data_source.name]

    def test_refresh_in_hmi_mode_refetches_the_list(self, hmi_browser, mock_data_source):
        calls = []

        def get_hmi_var_dict(refresh=False):
            calls.append(refresh)
            return dict(HMI_VARS)

        mock_data_source.get_hmi_var_dict = get_hmi_var_dict
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.refresh()
        assert calls == [False, True]

    def test_short_text_reverts_to_hmi_model(self, hmi_browser, mock_data_source):
        hmi_browser.hmi_check.setChecked(True)
        hmi_browser.tree.set_model('SEARCH')
        hmi_browser.searchbar.setText('ab')
        hmi_browser.update_display()
        assert hmi_browser.tree.model() is hmi_browser.tree.models[f'{mock_data_source.name}:HMI']

    def test_synoptic_leaf_label_carries_unit_type_and_description(self, hmi_browser):
        # Label contract: unit between square brackets, description after
        # the data type, all in the label itself.
        hmi_browser.hmi_check.setChecked(True)
        leaves = {item.key: item for item in hmi_browser.tree.model().root_item.children}
        assert leaves['VAR-A:FT01'].synoptic
        assert (leaves['VAR-A:FT01'].get_tree_variable_str()
                == 'VAR-A:FT01 [m3/s] float Coolant flow')

    def test_synoptic_leaf_shows_no_tooltip(self, hmi_browser, monkeypatch):
        # The label already carries the metadata; a tooltip would repeat it.
        import iplotWidgets.variableBrowser.variableTree as vt_module
        shown = []
        monkeypatch.setattr(vt_module.QToolTip, 'showText',
                            lambda *a, **k: shown.append(a))
        hmi_browser.hmi_check.setChecked(True)
        leaf_index = hmi_browser.tree.model().index(0, 0)
        hmi_browser.tree.handle_item_entered(leaf_index)
        assert shown == []

    def test_double_click_handler_expands_the_whole_branch(self, hmi_browser,
                                                           mock_data_source):
        def parse(names):
            document = {}
            for name in names:
                head, tail = name.split('-', 1)
                document.setdefault(head, {}).setdefault(tail.split(':')[0], {})[name] = ''
            return document

        mock_data_source.parse_search_to_dict = parse
        hmi_browser.hmi_check.setChecked(True)
        tree = hmi_browser.tree
        model = tree.model()

        top = model.index(0, 0)
        nested = model.index(0, 0, top)
        assert not tree.isExpanded(top) and not tree.isExpanded(nested)
        tree.expand_branch(top)
        assert tree.isExpanded(top) and tree.isExpanded(nested)

    def test_double_click_on_an_expanded_node_collapses_it(self, hmi_browser,
                                                            mock_data_source):
        def parse(names):
            document = {}
            for name in names:
                head, tail = name.split('-', 1)
                document.setdefault(head, {}).setdefault(tail.split(':')[0], {})[name] = ''
            return document

        mock_data_source.parse_search_to_dict = parse
        hmi_browser.hmi_check.setChecked(True)
        tree = hmi_browser.tree
        top = tree.model().index(0, 0)
        nested = tree.model().index(0, 0, top)

        # Driven through the signal so the slot wiring is covered too.
        tree.doubleClicked.emit(top)
        assert tree.isExpanded(top) and tree.isExpanded(nested)
        tree.doubleClicked.emit(top)
        assert not tree.isExpanded(top)
        tree.doubleClicked.emit(top)
        assert tree.isExpanded(top) and tree.isExpanded(nested)

    def test_search_result_double_click_expands_one_level_only(self, fast_browser,
                                                               mock_data_source):
        # Recursing a search result fires one blocking get_var_fields query
        # per variable under the node, which is what made a double-click on a
        # large result hang the browser; it opens a single level instead.
        mock_data_source.source_type = DS_CODAC_TYPE
        search_model = fast_browser.tree.models['SEARCH']
        search_model.data_source = mock_data_source
        search_model.load_document({'TOP': {'MID': {'LEAF': ''}}})
        fast_browser.tree.set_model('SEARCH')

        tree = fast_browser.tree
        model = tree.model()
        top = model.index(0, 0)
        nested = model.index(0, 0, top)
        tree.expand_branch(top)
        assert tree.isExpanded(top)
        assert not tree.isExpanded(nested)

    def test_synoptic_search_result_double_click_still_expands_the_branch(
            self, fast_browser, mock_data_source):
        # The synoptic exception: its metadata is already local, so the full
        # unfold costs nothing and stays the double-click behaviour even when
        # the tree shown is a search result.
        mock_data_source.source_type = DS_CODAC_TYPE
        search_model = fast_browser.tree.models['SEARCH']
        search_model.data_source = mock_data_source
        search_model.load_document({'TOP': {'MID': {'LEAF': ''}}},
                                   metadata={'LEAF': {'units': 'K', 'description': 'd',
                                                      'type': 'double'}})
        fast_browser.tree.set_model('SEARCH')

        tree = fast_browser.tree
        model = tree.model()
        top = model.index(0, 0)
        nested = model.index(0, 0, top)
        tree.expand_branch(top)
        assert tree.isExpanded(top) and tree.isExpanded(nested)

    def test_lazy_codac_tree_double_click_expands_one_level_only(self, fast_browser,
                                                                 mock_data_source):
        # Recursing the lazily loaded tree would fire one blocking server
        # query per level and per child; a double-click there opens a
        # single level.
        mock_data_source.source_type = DS_CODAC_TYPE
        model = fast_browser.tree.models[mock_data_source.name]
        model.load_document({'TOP': {'MID': {'LEAF': ''}}})
        fast_browser.tree.set_model(mock_data_source.name)

        tree = fast_browser.tree
        model = tree.model()
        top = model.index(0, 0)
        nested = model.index(0, 0, top)
        tree.expand_branch(top)
        assert tree.isExpanded(top)
        assert not tree.isExpanded(nested)


# Expose pytest classes so collection picks them up.
TestVariableBrowserConstruction = VariableBrowserConstructionTest
TestSearchFlow = SearchFlowTest
TestUpdateDisplay = UpdateDisplayTest
TestRefreshFlow = RefreshFlowTest
TestAddToTable = AddToTableTest
TestHmiVariables = HmiVariablesTest
