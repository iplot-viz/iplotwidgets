import pandas as pd
from PySide6.QtGui import QStandardItemModel
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Signal
from PySide6.QtWidgets import QTableView, QAbstractItemView, QHeaderView
from PySide6.QtCore import Qt
from typing import *

from iplotWidgets.sizing import FontScaledView

#: The columns of the variables listed: their data source, their name, and their data type in the tree (see
#: VarItem.data_type), which the list does not show.
COLUMNS = ['DS', 'Variable', 'Type']


class TableModel(QAbstractTableModel):
    layoutChanged = Signal()

    def __init__(self):
        super(TableModel, self).__init__()
        self._dataframe = pd.DataFrame(columns=COLUMNS)

    @property
    def dataframe(self) -> pd.DataFrame:
        """Return the data"""
        return self._dataframe

    @dataframe.setter
    def dataframe(self, dataframe: pd.DataFrame):
        """Set path of the current item"""
        self._dataframe = dataframe

    def data(self, index: Union[QModelIndex, QPersistentModelIndex], role: int = ...) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            value = self.dataframe.iloc[index.row(), index.column()]
            return str(value)

    def flags(self, index: Union[QModelIndex, QPersistentModelIndex]) -> Qt.ItemFlag:
        # An application can take the variables of the rows dragged, as MINT does on its canvas.
        return super().flags(index) | Qt.ItemFlag.ItemIsDragEnabled if index.isValid() else super().flags(index)

    def rowCount(self, parent: Union[QModelIndex, QPersistentModelIndex] = ...) -> int:
        return self.dataframe.shape[0]

    def columnCount(self, parent: Union[QModelIndex, QPersistentModelIndex] = ...) -> int:
        return 2

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                return str(self.dataframe.columns[section])

    def add_row(self, new_values: List):
        """Add a variable, as its data source, its name and optionally its data type."""
        new_values = list(new_values) + [''] * (len(COLUMNS) - len(new_values))
        new_dataframe = pd.DataFrame([new_values], columns=COLUMNS)
        self.dataframe = pd.concat([self.dataframe, new_dataframe]).reset_index(drop=True)
        self.layoutChanged.emit()

    def remove_rows(self, rows: list):
        self.dataframe = self.dataframe.drop(rows).reset_index(drop=True)
        self.layoutChanged.emit()

    def clear_model(self):
        self.dataframe = pd.DataFrame(columns=COLUMNS)
        self.layoutChanged.emit()

    def get_model_list(self):
        """The data source and the name of each variable."""
        return self.dataframe[['DS', 'Variable']].values.tolist()


class VariableTable(FontScaledView, QTableView):
    COLUMN_WIDTHS = {0: 100}

    def __init__(self):
        QTableView.__init__(self)
        self.setSelectionMode(self.selectionMode().ExtendedSelection)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.model = TableModel()
        self.setModel(self.model)
        self.apply_font_metrics()

    def mousePressEvent(self, event):
        # A drag starts only from selected rows, so a press elsewhere still selects by dragging.
        self.setDragEnabled(self.selectionModel().isSelected(self.indexAt(event.position().toPoint())))
        super().mousePressEvent(event)

    def remove_from_table(self):
        index = self.selectedIndexes()
        rows = list({ix.row() for ix in index})
        self.model.remove_rows(rows)
        self.clearSelection()

    def clear_table(self):
        self.model.clear_model()

    def get_variables_df(self) -> pd.DataFrame:
        return self.model.dataframe

    def get_variables_list(self):
        return self.model.get_model_list()
