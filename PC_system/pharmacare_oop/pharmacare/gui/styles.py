"""Application style sheet.  High-contrast colours, visible focus borders and large
click targets keep the interface accessible (Digital Public Goods: do no harm / inclusion)."""

STYLESHEET = """
* { font-family: 'Segoe UI', 'Noto Sans', 'DejaVu Sans', Arial, sans-serif; font-size: 13px; }
QMainWindow, QWidget { background: #f7f9fa; color: #14262b; }
QTabWidget::pane { border: 1px solid #b7c6ca; background: #ffffff; }
QTabBar::tab { padding: 9px 16px; background: #e3eaec; border: 1px solid #b7c6ca; border-bottom: none; }
QTabBar::tab:selected { background: #ffffff; font-weight: bold; color: #0b5d63; }
QTabBar::tab:focus { border: 2px solid #f2a900; }
QGroupBox { border: 1px solid #b7c6ca; border-radius: 6px; margin-top: 14px; padding: 10px; font-weight: bold; background: #ffffff; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #0b5d63; }
QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {
    background: #ffffff; border: 1px solid #6f878d; border-radius: 4px; padding: 4px 6px; min-height: 24px; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QComboBox:focus {
    border: 2px solid #0b5d63; }
QPushButton { background: #0b5d63; color: #ffffff; border: 2px solid #0b5d63; border-radius: 4px;
    padding: 6px 14px; font-weight: bold; min-height: 24px; }
QPushButton:hover { background: #0e7a82; border-color: #0e7a82; }
QPushButton:focus { border: 2px solid #f2a900; }
QPushButton:disabled { background: #a9b9bd; border-color: #a9b9bd; color: #f2f6f7; }
QPushButton[role="danger"] { background: #a8231b; border-color: #a8231b; }
QPushButton[role="danger"]:hover { background: #c22d24; border-color: #c22d24; }
QPushButton[role="secondary"] { background: #e3eaec; color: #0b5d63; border-color: #6f878d; }
QTableWidget { background: #ffffff; alternate-background-color: #eef4f5; gridline-color: #d3dee1;
    selection-background-color: #0b5d63; selection-color: #ffffff; }
QHeaderView::section { background: #0b5d63; color: #ffffff; padding: 6px; border: none; font-weight: bold; }
QLabel[role="total"] { font-size: 20px; font-weight: bold; color: #0b5d63; }
QLabel[role="hint"] { color: #3d555b; }
QStatusBar { background: #e3eaec; }
"""
