# gui/main_window.py

import logging

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QTextEdit, QMessageBox,
    QProgressBar,
)
from PySide6.QtGui import QTextCursor
from PySide6.QtCore import QObject, QThread, Signal, Slot

from serial.tools import list_ports

from core.elm import ELM327UDS
from core.general_scan import scan_ecus_generic
from brands.vag import ECUS as VAG_ECUS, DEFAULT_CODING_DID, run_ecu_info as vag_run_ecu_info
from brands.psa import ECUS as PSA_ECUS, run_ecu_info as psa_run_ecu_info
from brands.renault import ECUS as RENAULT_ECUS, run_ecu_info as renault_run_ecu_info


class QtLogHandler(logging.Handler):
    """Logging handler that appends messages to a QTextEdit via MainWindow.add_log."""
    def __init__(self, append_func):
        super().__init__()
        self.append_func = append_func

    def emit(self, record):
        msg = self.format(record)
        self.append_func(msg)


class ScriptWorker(QObject):
    finished = Signal()
    error = Signal(str)
    ecu_info_ready = Signal(dict)
    log = Signal(str)
    progress = Signal(int)  # 0–100
    stopping = Signal()

    def __init__(self, brand: str, script: str, elm: ELM327UDS,
                 ecu_name: str | None = None,
                 general_params: dict | None = None):
        super().__init__()
        self.brand = brand
        self.script = script
        self.elm = elm
        self.ecu_name = ecu_name
        self.general_params = general_params or {}
        self._stop = False

    @Slot()
    def run(self):
        try:
            if self.brand == "General":
                self._run_general()
            elif self.brand == "VAG":
                self._run_vag()
            elif self.brand == "PSA":
                self._run_psa()
            elif self.brand == "Renault":
                self._run_renault()
        except Exception as e:
            self.error.emit(str(e))
        finally:
            self.finished.emit()

    @Slot()
    def request_stop(self):
        self._stop = True
        self.stopping.emit()
        self._log("Stop requested by user…")

    # ---------- INTERNAL HELPERS ----------

    def _log(self, msg: str):
        self.log.emit(msg)

    def _progress_cb(self, current: int, total: int):
        if total <= 0:
            percent = 0
        else:
            percent = int(current * 100 / total)
        self.progress.emit(max(0, min(100, percent)))

    def _run_general(self):
        script = self.script

        if script.startswith("ECU Scan (Generic"):
            self._log("Starting generic ECU scan (11-bit, 0x700–0x7FF)…")
            results = scan_ecus_generic(
                self.elm,
                0x700,
                0x7FF,
                "3E00",
                log_func=self._log,
                is_29bit=False,
                should_stop=lambda: self._stop,
                progress_cb=self._progress_cb,
            )
            self._print_scan_results(results)

        elif script.startswith("ECU Scan (Custom"):
            # Read pre-captured params
            proto_text = self.general_params.get("proto_text", "CAN 11-bit")
            start_txt = self.general_params.get("start_id", "0x700")
            end_txt = self.general_params.get("end_id", "0x7FF")
            cmd = self.general_params.get("cmd", "3E00").replace(" ", "") or "3E00"

            def parse_id(txt: str) -> int:
                txt = txt.strip()
                if txt.lower().startswith("0x"):
                    return int(txt, 16)
                return int(txt, 10)

            try:
                start_id = parse_id(start_txt)
                end_id = parse_id(end_txt)
            except ValueError:
                self.error.emit("Invalid Start/End ID. Use hex (0x7E0) or decimal.")
                return

            is_29bit = "29" in proto_text

            self._log(
                f"Starting custom ECU scan ({'29-bit' if is_29bit else '11-bit'}) "
                f"from 0x{start_id:X} to 0x{end_id:X} with cmd {cmd}…"
            )

            results = scan_ecus_generic(
                self.elm,
                start_id,
                end_id,
                cmd,
                log_func=self._log,
                is_29bit=is_29bit,
                should_stop=lambda: self._stop,
                progress_cb=self._progress_cb,
            )
            self._print_scan_results(results)

    def _print_scan_results(self, results):
        self._log("--- ECU SCAN RESULTS ---")
        if not results:
            self._log("No ECUs responded.")
        else:
            for idx, (res, reqs) in enumerate(results.items(), 1):
                self._log(
                    f"{idx}. Resp ID 0x{res:X} → Req: {', '.join(hex(r) for r in reqs)}"
                )
        self._log("--- END SCAN ---")
        self.progress.emit(100)

    def _run_vag(self):
        if not self.ecu_name:
            self.error.emit("No VAG ECU selected.")
            return

        self._log(f"Running VAG ECU Info on: {self.ecu_name}")
        info = vag_run_ecu_info(self.elm, self.ecu_name, log_func=self._log)
        self.ecu_info_ready.emit(info)
        self.progress.emit(100)
        self._log("VAG ECU Info Complete.")

    def _run_psa(self):
        if not self.ecu_name:
            self.error.emit("No PSA ECU selected.")
            return

        self._log(f"Running PSA ECU Info on: {self.ecu_name}")
        info = psa_run_ecu_info(self.elm, self.ecu_name, log_func=self._log)
        self.ecu_info_ready.emit(info)
        self.progress.emit(100)
        self._log("PSA ECU Info Complete.")

    def _run_renault(self):
        if not self.ecu_name:
            self.error.emit("No Renault ECU selected.")
            return

        self._log(f"Running Renault ECU Info on: {self.ecu_name}")
        info = renault_run_ecu_info(self.elm, self.ecu_name, log_func=self._log)
        self.ecu_info_ready.emit(info)
        self.progress.emit(100)
        self._log("Renault ECU Info Complete.")


class MainWindow(QMainWindow):
    log_signal = Signal(str)

    def __init__(self):
        super().__init__()

        self.setWindowTitle("OBD-ELM Tool – Multi Brand Diagnostic Suite")
        self.resize(1000, 780)

        self.elm: ELM327UDS | None = None
        self._script_running = False
        self._thread: QThread | None = None
        self._worker: ScriptWorker | None = None

        self.log_signal.connect(self._append_log)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # ----------------------------------------------------------------------
        # TOP BAR — Port / Brand / Script / Theme / Run / Stop
        # ----------------------------------------------------------------------
        top = QHBoxLayout()

        # Serial port selection
        top.addWidget(QLabel("Serial Port:"))
        self.port_combo = QComboBox()
        self.port_combo.setEditable(True)
        self.port_combo.setMinimumWidth(150)
        top.addWidget(self.port_combo)

        self.refresh_ports_btn = QPushButton("Refresh Ports")
        top.addWidget(self.refresh_ports_btn)

        self.test_elm_btn = QPushButton("Test ELM")
        top.addWidget(self.test_elm_btn)

        # Brand / Script
        top.addWidget(QLabel("Brand:"))
        self.brand_combo = QComboBox()
        self.brand_combo.addItems(["General", "VAG", "PSA", "Renault"])
        top.addWidget(self.brand_combo)

        top.addWidget(QLabel("Script:"))
        self.script_combo = QComboBox()
        top.addWidget(self.script_combo)

        # Theme selector
        top.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Light", "Dark"])
        top.addWidget(self.theme_combo)

        self.run_btn = QPushButton("Run Script")
        top.addWidget(self.run_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        top.addWidget(self.stop_btn)

        main_layout.addLayout(top)

        # ----------------------------------------------------------------------
        # GENERAL CUSTOM SCAN CONTROLS
        # ----------------------------------------------------------------------
        custom = QHBoxLayout()

        self.custom_proto_label = QLabel("Protocol:")
        custom.addWidget(self.custom_proto_label)
        self.custom_proto_combo = QComboBox()
        self.custom_proto_combo.addItems(["CAN 11-bit", "CAN 29-bit"])
        custom.addWidget(self.custom_proto_combo)

        self.custom_start_label = QLabel("Start ID:")
        custom.addWidget(self.custom_start_label)
        self.custom_start_edit = QLineEdit("0x700")
        self.custom_start_edit.setMaximumWidth(80)
        custom.addWidget(self.custom_start_edit)

        self.custom_end_label = QLabel("End ID:")
        custom.addWidget(self.custom_end_label)
        self.custom_end_edit = QLineEdit("0x7FF")
        self.custom_end_edit.setMaximumWidth(80)
        custom.addWidget(self.custom_end_edit)

        self.custom_cmd_label = QLabel("UDS Cmd:")
        custom.addWidget(self.custom_cmd_label)
        self.custom_cmd_edit = QLineEdit("3E00")
        self.custom_cmd_edit.setMaximumWidth(80)
        custom.addWidget(self.custom_cmd_edit)

        custom.addStretch(1)
        main_layout.addLayout(custom)

        self._custom_widgets = [
            self.custom_proto_label, self.custom_proto_combo,
            self.custom_start_label, self.custom_start_edit,
            self.custom_end_label, self.custom_end_edit,
            self.custom_cmd_label, self.custom_cmd_edit,
        ]

        # ----------------------------------------------------------------------
        # ECU SELECTION (for brand-specific scripts)
        # ----------------------------------------------------------------------
        ecu_line = QHBoxLayout()
        self.ecu_label = QLabel("ECU:")
        ecu_line.addWidget(self.ecu_label)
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
        # PROGRESS BAR
        # ----------------------------------------------------------------------
        prog_line = QHBoxLayout()
        prog_line.addWidget(QLabel("Progress:"))
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        prog_line.addWidget(self.progress_bar)
        main_layout.addLayout(prog_line)

        # ----------------------------------------------------------------------
        # FOOTER BAR: ELM STATUS + Signature
        # ----------------------------------------------------------------------
        footer = QHBoxLayout()

        footer.addWidget(QLabel("ELM Status:"))
        self.elm_status_label = QLabel("Unknown")
        footer.addWidget(self.elm_status_label)

        footer.addStretch(1)

        self.signature_label = QLabel("Developed by Osias A.")
        self.signature_label.setStyleSheet("font-size: 11px; color: #888;")
        footer.addWidget(self.signature_label)

        main_layout.addLayout(footer)

        # ----------------------------------------------------------------------
        # SIGNALS
        # ----------------------------------------------------------------------
        self.brand_combo.currentTextChanged.connect(self.on_brand_change)
        self.script_combo.currentTextChanged.connect(self.on_script_change)
        self.run_btn.clicked.connect(self.on_run)
        self.stop_btn.clicked.connect(self.on_stop)
        self.theme_combo.currentTextChanged.connect(self.on_theme_change)
        self.refresh_ports_btn.clicked.connect(self.refresh_ports)
        self.test_elm_btn.clicked.connect(self.on_test_elm)

        handler = QtLogHandler(self.add_log)
        handler.setLevel(logging.INFO)
        logging.getLogger().addHandler(handler)

        # Init
        self.refresh_ports()
        self.on_brand_change("General")
        self.on_theme_change("Light")
        self.add_log("GUI Loaded — Ready.")

    # --------------------------------------------------------------------------
    # LOG HELPERS
    # --------------------------------------------------------------------------
    def add_log(self, msg: str):
        self.log_signal.emit(msg)

    @Slot(str)
    def _append_log(self, msg: str):
        self.log.append(msg)
        self.log.moveCursor(QTextCursor.End)

    def error(self, msg: str):
        QMessageBox.critical(self, "Error", msg)

    def _set_elm_status(self, text: str):
        self.elm_status_label.setText(text)

    def get_selected_port(self) -> str:
        current_text = self.port_combo.currentText().strip()
        idx = self.port_combo.currentIndex()
        user_port = self.port_combo.itemData(idx)
        if isinstance(user_port, str) and user_port:
            return user_port
        return current_text

    # --------------------------------------------------------------------------
    # THEME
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
            app.setStyleSheet("")
        self.signature_label.setStyleSheet("color: #444444; font-size: 11px;")

    def apply_dark_theme(self):
        app = QApplication.instance()
        if not app:
            return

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
        self.signature_label.setStyleSheet("color: #BBBBBB; font-size: 11px;")

    # --------------------------------------------------------------------------
    # PORT / ELM
    # --------------------------------------------------------------------------
    def refresh_ports(self):
        self.port_combo.clear()
        ports = list(list_ports.comports())
        if not ports:
            self.port_combo.addItem("")
            self.add_log("No serial ports detected. Plug the ELM USB and click 'Refresh Ports'.")
        else:
            for p in ports:
                label = f"{p.device} ({p.description})"
                self.port_combo.addItem(label, userData=p.device)
            self.port_combo.setCurrentIndex(0)
            self.add_log(f"Detected {len(ports)} serial port(s).")

    def on_test_elm(self):
        port = self.get_selected_port()
        if not port:
            return self.error("Select or enter a serial port before testing ELM.")

        self.add_log(f"Testing ELM on port '{port}'...")
        self._set_elm_status("Testing...")

        test_elm = ELM327UDS(port)

        try:
            test_elm.open()
            self.add_log("Serial port opened OK.")

            lines_z = test_elm.send_at("Z", timeout=3.0)
            self.add_log(f"ATZ -> {lines_z}")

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
    # BRAND / SCRIPT
    # --------------------------------------------------------------------------
    def on_brand_change(self, brand: str):
        self.script_combo.clear()

        if brand == "General":
            self.script_combo.addItem("ECU Scan (Generic 11-bit 0x700-0x7FF)")
            self.script_combo.addItem("ECU Scan (Custom)")
            self.ecu_label.setVisible(False)
            self.ecu_combo.setVisible(False)

        elif brand == "VAG":
            self.script_combo.addItem("ECU Info (VIN/PN/SW/Coding)")
            self.ecu_label.setVisible(True)
            self.ecu_combo.setVisible(True)
            self.ecu_combo.clear()
            self.ecu_combo.addItems(sorted(VAG_ECUS.keys()))

        elif brand == "PSA":
            self.script_combo.addItem("ECU Info (VIN/PN/SW)")
            self.ecu_label.setVisible(True)
            self.ecu_combo.setVisible(True)
            self.ecu_combo.clear()
            self.ecu_combo.addItems(sorted(PSA_ECUS.keys()))

        elif brand == "Renault":
            self.script_combo.addItem("ECU Info (VIN/PN/SW)")
            self.ecu_label.setVisible(True)
            self.ecu_combo.setVisible(True)
            self.ecu_combo.clear()
            self.ecu_combo.addItems(sorted(RENAULT_ECUS.keys()))

        self.on_script_change(self.script_combo.currentText())
        self.add_log(f"Brand switched to: {brand}")

    def on_script_change(self, script: str):
        show_custom = (
            self.brand_combo.currentText() == "General"
            and script.startswith("ECU Scan (Custom)")
        )
        for w in self._custom_widgets:
            w.setVisible(show_custom)

    # --------------------------------------------------------------------------
    # RUN / STOP
    # --------------------------------------------------------------------------
    def on_run(self):
        if self._script_running:
            return self.error("A script is already running. Please wait or press Stop.")

        port = self.get_selected_port()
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
            self._set_elm_status("Connected (script running)")
        except Exception as e:
            self._set_elm_status("Error")
            return self.error(f"Failed to connect: {e}")

        ecu_name = None
        general_params = None

        if brand in ("VAG", "PSA", "Renault"):
            ecu_name = self.ecu_combo.currentText()
            if not ecu_name:
                return self.error(f"Select an ECU for {brand}.")

        if brand == "General" and script.startswith("ECU Scan (Custom"):
            general_params = {
                "proto_text": self.custom_proto_combo.currentText(),
                "start_id": self.custom_start_edit.text(),
                "end_id": self.custom_end_edit.text(),
                "cmd": self.custom_cmd_edit.text(),
            }

        self._script_running = True
        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress_bar.setValue(0)

        self._thread = QThread(self)
        self._worker = ScriptWorker(
            brand=brand,
            script=script,
            elm=self.elm,
            ecu_name=ecu_name,
            general_params=general_params,
        )
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.log.connect(self.add_log)
        self._worker.error.connect(self.error)
        self._worker.ecu_info_ready.connect(self.on_ecu_info_ready)
        self._worker.progress.connect(self.on_progress)
        self._worker.finished.connect(self.on_worker_finished)
        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def on_stop(self):
        if self._worker is not None:
            self.add_log("Stop button pressed. Requesting script to stop…")
            self._worker.request_stop()
        else:
            self.add_log("No active worker to stop.")

    # --------------------------------------------------------------------------
    # WORKER CALLBACKS
    # --------------------------------------------------------------------------
    def on_ecu_info_ready(self, info: dict):
        self.vin.setText(info.get("vin", ""))
        self.part.setText(info.get("part", ""))
        self.sw.setText(info.get("swv", ""))
        self.coding_hex.setText(info.get("coding_hex", "(n/a)"))
        self.coding_txt.setText(info.get("coding_txt", "(n/a)"))

    @Slot(int)
    def on_progress(self, value: int):
        self.progress_bar.setValue(value)

    def on_worker_finished(self):
        self._script_running = False
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self._set_elm_status("Connected (idle)")
        self.add_log("Script finished.")
