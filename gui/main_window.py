# gui/main_window.py

import logging

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QTextEdit, QMessageBox
)
from PySide6.QtGui import QTextCursor

from serial.tools import list_ports

from core.elm import ELM327UDS
from core.general_scan import scan_ecus_generic
from core.utils import decode_ascii_from_hex
from brands.vag import ECUS, DEFAULT_CODING_DID, run_ecu_info


class QtLogHandler(logging.Handler):
    """Logging handler that appends messages to a QTextEdit."""
    def __init__(self, append_func):
        super().__init__()
        self.append_func = append_func

    def emit(self, record):
        msg = self.format(record)
        self.append_func(msg)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("OBD-ELM Tool – Multi Brand Diagnostic Suite")
        self.resize(980, 720)

        self.elm: ELM327UDS | None = None

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # ----------------------------------------------------------------------
        # TOP BAR — Port / Brand / Script / Theme / Run Button
        # ----------------------------------------------------------------------
        top = QHBoxLayout()

        # --- Serial port selection ---
        top.addWidget(QLabel("Serial Port:"))
        self.port_combo = QComboBox()
        self.port_combo.setEditable(True)  # allow manual typing (e.g. COM7)
        self.port_combo.setMinimumWidth(120)
        top.addWidget(self.port_combo)

        self.refresh_ports_btn = QPushButton("Refresh Ports")
        top.addWidget(self.refresh_ports_btn)

        self.test_elm_btn = QPushButton("Test ELM")
        top.addWidget(self.test_elm_btn)

        # --- Brand / Script ---
        top.addWidget(QLabel("Brand:"))
        self.brand_combo = QComboBox()
        self.brand_combo.addItems(["General", "VAG"])
        top.addWidget(self.brand_combo)

        top.addWidget(QLabel("Script:"))
        self.script_combo = QComboBox()
        top.addWidget(self.script_combo)

        # --- Theme selector ---
        top.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Light", "Dark"])
        top.addWidget(self.theme_combo)

        self.run_btn = QPushButton("Run Script")
        top.addWidget(self.run_btn)

        main_layout.addLayout(top)

        # ----------------------------------------------------------------------
        # ECU SELECTION (for VAG only)
        # ----------------------------------------------------------------------
        ecu_line = QHBoxLayout()
        ecu_line.addWidget(QLabel("ECU:"))
        self.ecu_combo = QComboBox()
        ecu_line.addWidget(self.ecu_combo)
        main_layout.addLayout(ecu_line)

        # ----------------------------------------------------------------------
        # ECU INFORMATION (VIN/PN/SW/Coding)
        # ----------------------------------------------------------------------
        info_line = QHBoxLayout()

        # Left side
        left = QVBoxLayout()
        left.addWidget(QLabel("VIN:"))
        self.vin = QLineEdit()
        self.vin.setReadOnly(True)
        left.addWidget(self.vin)

        left.addWidget(QLabel("Part Number:"))
        self.part = QLineEdit()
        self.part.setReadOnly(True)
        left.addWidget(self.part)

        left.addWidget(QLabel("Software Version:"))
        self.sw = QLineEdit()
        self.sw.setReadOnly(True)
        left.addWidget(self.sw)

        # Right side
        right = QVBoxLayout()
        right.addWidget(QLabel(f"Coding (DID {DEFAULT_CODING_DID}):"))
        self.coding_hex = QLineEdit()
        self.coding_hex.setReadOnly(True)
        right.addWidget(self.coding_hex)

        right.addWidget(QLabel("Coding (ASCII / decoded):"))
        self.coding_txt = QLineEdit()
        self.coding_txt.setReadOnly(True)
        right.addWidget(self.coding_txt)

        info_line.addLayout(left)
        info_line.addLayout(right)
        main_layout.addLayout(info_line)

        # ----------------------------------------------------------------------
        # LOG WINDOW
        # ----------------------------------------------------------------------
        main_layout.addWidget(QLabel("Log:"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        main_layout.addWidget(self.log)

        # ----------------------------------------------------------------------
        # ELM STATUS BAR (simple label at bottom)
        # ----------------------------------------------------------------------
        status_line = QHBoxLayout()
        status_line.addWidget(QLabel("ELM Status:"))
        self.elm_status_label = QLabel("Unknown")
        status_line.addWidget(self.elm_status_label)
        status_line.addStretch(1)
        main_layout.addLayout(status_line)

        # ----------------------------------------------------------------------
        # SIGNALS
        # ----------------------------------------------------------------------
        self.brand_combo.currentTextChanged.connect(self.on_brand_change)
        self.run_btn.clicked.connect(self.on_run)
        self.theme_combo.currentTextChanged.connect(self.on_theme_change)
        self.refresh_ports_btn.clicked.connect(self.refresh_ports)
        self.test_elm_btn.clicked.connect(self.on_test_elm)

        # Logging → GUI
        handler = QtLogHandler(self.add_log)
        handler.setLevel(logging.INFO)
        logging.getLogger().addHandler(handler)

        # Initialize default brand + theme + ports
        self.refresh_ports()
        self.on_brand_change("General")
        self.on_theme_change("Light")
        self.add_log("GUI Loaded — Ready.")

    # --------------------------------------------------------------------------
    # UI Helpers
    # --------------------------------------------------------------------------
    def add_log(self, msg: str):
        self.log.append(msg)
        self.log.moveCursor(QTextCursor.End)

    def error(self, msg: str):
        QMessageBox.critical(self, "Error", msg)

    def get_selected_port(self) -> str:
        """Get currently selected / typed serial port string."""
        return self.port_combo.currentText().strip()

    # --------------------------------------------------------------------------
    # Theme handling
    # --------------------------------------------------------------------------
    def on_theme_change(self, mode: str):
        mode = (mode or "Light").strip().lower()
        if mode == "dark":
            self.apply_dark_theme()
            self.add_log("Theme switched to Dark.")
        else:
            self.apply_light_theme()
            self.add_log("Theme switched to Light.")

    def apply_light_theme(self):
        app = QApplication.instance()
        if app:
            app.setStyleSheet("")  # default OS style

    def apply_dark_theme(self):
        app = QApplication.instance()
        if not app:
            return

        # Simple dark stylesheet (can be tuned later)
        dark_qss = """
        QWidget {
            background-color: #232629;
            color: #EEEEEE;
            selection-background-color: #3DAEE9;
            selection-color: #FFFFFF;
        }
        QLineEdit, QComboBox, QTextEdit {
            background-color: #2E3136;
            color: #FFFFFF;
            border: 1px solid #444444;
            padding: 3px;
        }
        QLabel {
            color: #DDDDDD;
        }
        QPushButton {
            background-color: #3A3F44;
            color: #FFFFFF;
            border: 1px solid #555555;
            padding: 5px 10px;
        }
        QPushButton:hover {
            background-color: #50575E;
        }
        QScrollBar:vertical {
            background: #2E3136;
            width: 10px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: #555A60;
            min-height: 20px;
        }
        QScrollBar::add-line:vertical,
        QScrollBar::sub-line:vertical {
            height: 0px;
        }
        """
        app.setStyleSheet(dark_qss)

    # --------------------------------------------------------------------------
    # Port handling / ELM status
    # --------------------------------------------------------------------------
    def refresh_ports(self):
        """Scan available serial ports and populate the combo box."""
        self.port_combo.clear()
        ports = list(list_ports.comports())
        if not ports:
            self.port_combo.addItem("")  # allow manual typing
            self.add_log("No serial ports detected. Plug the ELM USB and click 'Refresh Ports'.")
        else:
            for p in ports:
                # Example: "COM3 (USB-SERIAL CH340)"
                label = f"{p.device} ({p.description})"
                self.port_combo.addItem(label, userData=p.device)
            # Select first port by default
            self.port_combo.setCurrentIndex(0)
            self.add_log(f"Detected {len(ports)} serial port(s).")

    def _set_elm_status(self, text: str):
        self.elm_status_label.setText(text)

    def on_test_elm(self):
        """
        Try to open the selected port, send ATZ and ATI,
        and report whether the ELM responds.
        """
        # Determine actual port string:
        current_text = self.port_combo.currentText().strip()
        # If user selected an entry with "COMx (desc)", use its userData if available
        idx = self.port_combo.currentIndex()
        user_port = self.port_combo.itemData(idx)
        port = user_port if isinstance(user_port, str) and user_port else current_text

        if not port:
            return self.error("Select or enter a serial port before testing ELM.")

        self.add_log(f"Testing ELM on port '{port}'...")
        self._set_elm_status("Testing...")

        test_elm = ELM327UDS(port)

        try:
            test_elm.open()
            self.add_log("Serial port opened OK.")

            # Send ATZ (reset)
            lines_z = test_elm.send_at("Z", timeout=3.0)
            self.add_log(f"ATZ -> {lines_z}")

            # Send ATI (identify interface)
            lines_i = test_elm.send_at("I", timeout=3.0)
            self.add_log(f"ATI -> {lines_i}")

            if lines_i:
                self._set_elm_status("ELM OK")
                self.add_log("✅ ELM appears to be responding correctly.")
            else:
                self._set_elm_status("No response")
                self.add_log("⚠️ No response to ATI. Check cable/ignition/driver.")

        except Exception as e:
            self._set_elm_status("Error")
            self.add_log(f"❌ ELM test failed: {e}")
            self.error(f"ELM test failed: {e}")
        finally:
            try:
                test_elm.close()
            except Exception:
                pass

    # --------------------------------------------------------------------------
    # Brand Switching
    # --------------------------------------------------------------------------
    def on_brand_change(self, brand):
        self.script_combo.clear()

        if brand == "General":
            self.script_combo.addItem("ECU Scan (Generic 11-bit 0x700-0x7FF)")
            self.ecu_combo.setVisible(False)

        elif brand == "VAG":
            self.script_combo.addItem("ECU Info (VIN/PN/SW/Coding)")
            self.ecu_combo.setVisible(True)
            self.ecu_combo.clear()
            self.ecu_combo.addItems(sorted(ECUS.keys()))

        self.add_log(f"Brand switched to: {brand}")

    # --------------------------------------------------------------------------
    # RUN SCRIPTS BASED ON BRAND
    # --------------------------------------------------------------------------
    def on_run(self):
        # Determine actual port string:
        current_text = self.port_combo.currentText().strip()
        idx = self.port_combo.currentIndex()
        user_port = self.port_combo.itemData(idx)
        port = user_port if isinstance(user_port, str) and user_port else current_text

        if not port:
            return self.error("Enter or select a serial port (e.g. COM3).")

        brand = self.brand_combo.currentText()
        script = self.script_combo.currentText()

        self.add_log(f"Running '{script}' on brand '{brand}' using port '{port}'…")

        try:
            if self.elm is not None:
                self.elm.close()
            self.elm = ELM327UDS(port)
            self.elm.open()
            self.add_log("ELM327 connected.")
            self._set_elm_status("Connected")
        except Exception as e:
            self._set_elm_status("Error")
            return self.error(f"Failed to connect: {e}")

        if brand == "General":
            self.run_general(script)
        elif brand == "VAG":
            self.run_vag(script)

    # --------------------------------------------------------------------------
    # GENERAL BRAND
    # --------------------------------------------------------------------------
    def run_general(self, script):
        if script.startswith("ECU Scan"):
            self.add_log("Starting generic ECU scan…")
            results = scan_ecus_generic(
                self.elm,
                0x700,
                0x7FF,
                "3E00",
                log_func=self.add_log
            )
            self.add_log("--- ECU SCAN RESULTS ---")
            if not results:
                self.add_log("No ECUs responded.")
            else:
                for idx, (res, reqs) in enumerate(results.items(), 1):
                    self.add_log(
                        f"{idx}. Resp ID 0x{res:03X} → Req: {', '.join(hex(r) for r in reqs)}"
                    )
            self.add_log("--- END SCAN ---")

    # --------------------------------------------------------------------------
    # VAG BRAND
    # --------------------------------------------------------------------------
    def run_vag(self, script):
        ecu = self.ecu_combo.currentText()
        if not ecu:
            return self.error("Select an ECU.")

        self.add_log(f"Running VAG ECU Info on: {ecu}")

        try:
            info = run_ecu_info(self.elm, ecu, log_func=self.add_log)
        except Exception as e:
            return self.error(f"VAG ECU Info error: {e}")

        self.vin.setText(info["vin"])
        self.part.setText(info["part"])
        self.sw.setText(info["swv"])
        self.coding_hex.setText(info["coding_hex"])
        self.coding_txt.setText(info["coding_txt"])

        self.add_log("VAG ECU Info Complete.")
