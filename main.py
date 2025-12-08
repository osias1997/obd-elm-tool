# main.py
import sys
from PySide6.QtWidgets import QApplication
from gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    print("GUI started, entering Qt event loop...")  # debug print
    sys.exit(app.exec())


if __name__ == "__main__":
    print("Launching main() from main.py")  # debug print
    main()
