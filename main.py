import tkinter as tk

from app.ui.gui import BacktestingApp
from app.ui.login import LoginDialog


def main():
    root = tk.Tk()
    root.withdraw()

    login = LoginDialog(root)
    root.wait_window(login)

    if not login.user:
        root.destroy()
        return

    root.deiconify()
    BacktestingApp(root, login.user)
    root.mainloop()


if __name__ == "__main__":
    main()
