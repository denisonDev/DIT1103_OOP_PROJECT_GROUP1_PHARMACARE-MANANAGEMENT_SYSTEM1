"""Application entry point: connect to PostgreSQL, sign in, then open the main window."""
import sys

from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from ..auth import AuthService
from ..config import DBConfig, load_env_file
from ..db import Database, Repositories
from ..exceptions import DatabaseError
from .login import LoginDialog, NewAccountDialog
from .main_window import MainWindow
from .styles import STYLESHEET


def sign_in(auth):
    """First run: create the first (manager) account.  Then show the login box.
    Returns the logged-in UserAccount, or None when the user closes the dialog."""
    if not auth.has_users():
        staff = auth.staff_without_account()
        if not staff:
            QMessageBox.critical(None, "PharmaCare", "There are no staff members in the database. "
                                 "Load sql/pharmacare_schema.sql first.")
            return None
        if not NewAccountDialog(auth, staff, first_run=True).exec():
            return None
        QMessageBox.information(None, "PharmaCare", "Account created. Please sign in.")
    dialog = LoginDialog(auth)
    return dialog.user if dialog.exec() == QDialog.DialogCode.Accepted else None


def run():
    load_env_file()
    config = DBConfig.from_env()
    app = QApplication(sys.argv)
    app.setApplicationName("PharmaCare")
    app.setStyleSheet(STYLESHEET)

    db = Database(config)
    try:
        db.connect()
        auth = AuthService(db)
        auth.ensure_table()                       # creates app_users if sql/pharmacare_login.sql was not run
    except DatabaseError as error:
        QMessageBox.critical(
            None, "PharmaCare - database connection",
            f"{error}\n\nCheck the settings in your .env file (see .env.example) and make sure "
            f"PostgreSQL is running and sql/pharmacare_schema.sql has been loaded.")
        return 1

    code = 0
    while True:                                   # loop: "Log out" returns to the login box
        user = sign_in(auth)
        if user is None:
            break
        window = MainWindow(Repositories(db), config, auth, user)
        window.show()
        code = app.exec()
        if not window.logged_out:
            break
    db.close()
    return code
