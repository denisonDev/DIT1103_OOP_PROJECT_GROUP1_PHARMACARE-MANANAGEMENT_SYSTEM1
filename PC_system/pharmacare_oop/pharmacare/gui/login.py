"""Login screens: sign-in, first-run setup, password dialogs and the Users tab (managers)."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                             QLineEdit, QVBoxLayout, QWidget)

from ..exceptions import PharmaCareError
from .widgets import confirm, fill_combo, fill_table, make_button, make_table, selected_pk, show_error, show_info


def _password_edit(name):
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.EchoMode.Password)
    edit.setAccessibleName(name)
    return edit


def _show_password_box(*edits):
    box = QCheckBox("Show password")
    box.toggled.connect(lambda on: [e.setEchoMode(QLineEdit.EchoMode.Normal if on
                                                  else QLineEdit.EchoMode.Password) for e in edits])
    return box


class LoginDialog(QDialog):
    """Asks for username and password; `self.user` holds the account after a successful login."""

    def __init__(self, auth, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.user = None
        self.setWindowTitle("PharmaCare - Sign in")
        self.setMinimumWidth(380)
        title = QLabel("PharmaCare Pharmacy Management System")
        title.setProperty("role", "total")
        title.setWordWrap(True)
        hint = QLabel("Sign in with your staff account.")
        hint.setProperty("role", "hint")
        self.username = QLineEdit()
        self.username.setAccessibleName("Username")
        self.password = _password_edit("Password")
        self.message = QLabel("")
        self.message.setStyleSheet("color: #a8231b; font-weight: bold;")
        self.message.setWordWrap(True)
        self.message.setAccessibleName("Login message")
        form = QFormLayout()
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        login = make_button("Sign in")
        login.setDefault(True)
        login.clicked.connect(self.attempt)
        quit_button = make_button("Exit", "secondary")
        quit_button.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(quit_button)
        row.addWidget(login)
        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(_show_password_box(self.password))
        layout.addWidget(self.message)
        layout.addLayout(row)
        self.username.setFocus()

    def attempt(self):
        try:
            self.user = self.auth.authenticate(self.username.text(), self.password.text())
        except PharmaCareError as error:
            self.message.setText(str(error))
            self.password.clear()
            self.password.setFocus()
            return
        self.accept()


class NewAccountDialog(QDialog):
    """Create an account for a staff member (also used for the very first manager account)."""

    def __init__(self, auth, staff_members, first_run=False, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.setWindowTitle("Create the first account" if first_run else "New user account")
        self.setMinimumWidth(420)
        self.staff = QComboBox()
        self.staff.setAccessibleName("Staff member")
        fill_combo(self.staff, [(f"{s.full_name} ({s.job_role})", s.pk) for s in staff_members])
        self.username = QLineEdit()
        self.username.setAccessibleName("Username")
        self.password = _password_edit("Password")
        self.confirm = _password_edit("Confirm password")
        intro = QLabel("No account exists yet. Create the first account - choose a Manager."
                       if first_run else
                       "The role of the account is the job role of the staff member.")
        intro.setWordWrap(True)
        intro.setProperty("role", "hint")
        rules = QLabel("Username: 3-30 letters, digits, '.' or '_'.   "
                       "Password: at least 8 characters with a letter and a digit.")
        rules.setWordWrap(True)
        rules.setProperty("role", "hint")
        form = QFormLayout()
        form.addRow("Staff member *", self.staff)
        form.addRow("Username *", self.username)
        form.addRow("Password *", self.password)
        form.addRow("Confirm password *", self.confirm)
        save = make_button("Create account")
        save.setDefault(True)
        save.clicked.connect(self.save)
        cancel = make_button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(_show_password_box(self.password, self.confirm))
        layout.addWidget(rules)
        layout.addLayout(row)

    def save(self):
        if self.staff.currentData() is None:
            show_error(self, "There is no staff member without an account.")
            return
        if self.password.text() != self.confirm.text():
            show_error(self, "The two passwords are not the same.")
            return
        try:
            self.auth.create_user(self.staff.currentData(), self.username.text(), self.password.text())
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.accept()


class PasswordDialog(QDialog):
    """Change your own password (asks the old one) or reset someone else's (manager)."""

    def __init__(self, auth, user_id, reset=False, who="", parent=None):
        super().__init__(parent)
        self.auth, self.user_id, self.reset = auth, user_id, reset
        self.setWindowTitle(f"Reset password - {who}" if reset else "Change password")
        self.setMinimumWidth(380)
        self.old = _password_edit("Current password")
        self.new = _password_edit("New password")
        self.confirm = _password_edit("Confirm new password")
        form = QFormLayout()
        if not reset:
            form.addRow("Current password *", self.old)
        form.addRow("New password *", self.new)
        form.addRow("Confirm new password *", self.confirm)
        save = make_button("Save")
        save.setDefault(True)
        save.clicked.connect(self.save)
        cancel = make_button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(_show_password_box(self.old, self.new, self.confirm))
        layout.addLayout(row)

    def save(self):
        if self.new.text() != self.confirm.text():
            show_error(self, "The two new passwords are not the same.")
            return
        try:
            if self.reset:
                self.auth.reset_password(self.user_id, self.new.text())
            else:
                self.auth.change_password(self.user_id, self.old.text(), self.new.text())
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.accept()


class UsersTab(QWidget):
    """Managers only: create accounts, reset passwords, enable or disable accounts."""

    def __init__(self, auth, current_user, parent=None):
        super().__init__(parent)
        self.auth, self.current_user = auth, current_user
        self.users = {}
        self.table = make_table(["ID", "Username", "Staff member", "Role", "Active", "Locked",
                                 "Last login"], "User accounts")
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.add_btn = make_button("New account")
        self.add_btn.clicked.connect(self.add_user)
        self.reset_btn = make_button("Reset password", "secondary")
        self.reset_btn.clicked.connect(self.reset_password)
        self.toggle_btn = make_button("Disable / enable", "danger",
                                      "A disabled account cannot sign in (you cannot disable yourself)")
        self.toggle_btn.clicked.connect(self.toggle_active)
        row = QHBoxLayout()
        for button in (self.add_btn, self.reset_btn, self.toggle_btn):
            row.addWidget(button)
        row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addLayout(row)
        self._selection_changed()

    def on_show(self):
        try:
            users = self.auth.list_users()
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.users = {u.user_id: u for u in users}
        fill_table(self.table,
                   [[u.user_id, u.username, u.full_name, u.role, "Yes" if u.is_active else "No",
                     "Yes" if u.is_locked else "", u.last_login] for u in users],
                   [u.user_id for u in users])
        self._selection_changed()

    def _selected(self):
        return self.users.get(selected_pk(self.table))

    def _selection_changed(self):
        user = self._selected()
        self.reset_btn.setEnabled(user is not None)
        self.toggle_btn.setEnabled(user is not None and user.user_id != self.current_user.user_id)

    def add_user(self):
        try:
            candidates = self.auth.staff_without_account()
        except PharmaCareError as error:
            show_error(self, error)
            return
        if not candidates:
            show_info(self, "Every staff member already has an account. Add staff first (Staff tab).")
            return
        if NewAccountDialog(self.auth, candidates, parent=self).exec():
            self.on_show()

    def reset_password(self):
        user = self._selected()
        if user and PasswordDialog(self.auth, user.user_id, True, user.username, self).exec():
            show_info(self, f"Password of '{user.username}' was changed.")
            self.on_show()

    def toggle_active(self):
        user = self._selected()
        if user is None:
            return
        action = "disable" if user.is_active else "enable"
        if not confirm(self, f"Do you want to {action} the account '{user.username}'?"):
            return
        try:
            self.auth.set_active(user.user_id, not user.is_active)
        except PharmaCareError as error:
            show_error(self, error)
            return
        self.on_show()
