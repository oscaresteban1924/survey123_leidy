from __future__ import annotations

from pathlib import Path
import getpass
import os

from PySide6.QtCore import QObject, QSettings, QThread, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QDesktopServices, QFont, QFontDatabase, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QCheckBox, QComboBox, QDockWidget, QFileDialog,
    QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QStackedWidget,
    QTextEdit, QToolButton,
    QVBoxLayout, QWidget, QInputDialog,
)

from .arcgis_service import Survey123Service
from .batch import process_batch
from .detector import detect_mapping, schema_fingerprint, semantic_signature
from .io_utils import read_table
from .inventory import write_structure_inventory
from .governance import GovernanceLedger
from .intelligence import mapping_evidence, mapping_risk_summary
from .preflight import write_preflight_report
from .policy import load_policy
from .portfolio import scan_survey_portfolio
from .custom_rules import load_rulepack
from .reporting import generate_html_report
from .review_control import prepare_review_packet, approve_review_packet, apply_review_packet
from .recipes import RecipeStore
from .release import approve_release_candidate
from .schema import APP_VERSION, MappingRecipe, STANDARD_FIELDS
from .territory import TerritoryResolver


MAP_ATTR = {
    "id_enc": "id_source", "cod_com": "comuna_source", "cod_bar": "barrio_sources",
    "longitud": "lon_source", "latitud": "lat_source", "coord_x": "x_source",
    "coord_y": "y_source", "fecha": "fecha_source", "hr_inicio": "start_source",
    "hr_fin": "end_source", "disposit": "device_source", "cod_manz": "manzana_source",
    "observ": "observ_source",
}

FIELD_LABELS = {
    "id_enc": "Identificador de la encuesta", "cod_com": "Comuna o corregimiento",
    "cod_bar": "Barrio o vereda", "longitud": "Longitud", "latitud": "Latitud",
    "coord_x": "Coordenada X", "coord_y": "Coordenada Y", "fecha": "Fecha",
    "hr_inicio": "Hora de inicio", "hr_fin": "Hora de finalización",
    "disposit": "Dispositivo utilizado", "cod_manz": "Manzana catastral",
    "observ": "Observaciones",
}

FIELD_DESCRIPTIONS = {
    "id_enc": "Código único que identifica cada respuesta.",
    "cod_com": "Nombre o código de la comuna o corregimiento.",
    "cod_bar": "Nombre o código del barrio o vereda.",
    "longitud": "Coordenada en grados; normalmente cercana a -75 en Medellín.",
    "latitud": "Coordenada en grados; normalmente cercana a 6 en Medellín.",
    "coord_x": "Coordenada X proyectada, expresada en metros.",
    "coord_y": "Coordenada Y proyectada, expresada en metros.",
    "fecha": "Fecha en que se realizó la encuesta.",
    "hr_inicio": "Hora en que comenzó la captura.",
    "hr_fin": "Hora en que terminó la captura.",
    "disposit": "Equipo o aplicación utilizada para capturar la encuesta.",
    "cod_manz": "Código de la manzana, cuando el proyecto lo utiliza.",
    "observ": "Comentarios u observaciones registradas en campo.",
}

APP_QSS = r"""
QWidget {
    font-size: 13px;
    color: #182230;
}
QMainWindow, QWidget#AppRoot { background: #F6F7F9; }
QFrame#Sidebar { background: #111827; border: none; }
QFrame#BrandMark { background: #4F6BED; border-radius: 10px; }
QLabel#BrandMarkText { color: white; font-size: 16px; font-weight: 800; }
QLabel#Brand { color: #FFFFFF; font-size: 17px; font-weight: 750; }
QLabel#BrandSub { color: #8993A4; font-size: 11px; }
QLabel#NavSection { color: #667085; font-size: 10px; font-weight: 700; padding: 0 10px; }
QPushButton[nav="true"] {
    color: #AEB7C6; background: transparent; border: none; border-radius: 9px;
    min-height: 42px; padding: 0 12px; text-align: left; font-weight: 600;
}
QPushButton[nav="true"]:hover { background: #1F2937; color: #FFFFFF; }
QPushButton[nav="true"][active="true"] { background: #263247; color: #FFFFFF; }
QFrame#SidebarStatus { background: #182233; border: 1px solid #293548; border-radius: 12px; }
QLabel#SidebarStatusTitle { color: #FFFFFF; font-size: 11px; font-weight: 700; }
QLabel#SidebarStatusCopy { color: #8993A4; font-size: 10px; }
QFrame#TopBar { background: #F6F7F9; border-bottom: 1px solid #E8EAEE; }
QLabel#PageTitle { color: #667085; font-size: 12px; font-weight: 600; }
QLabel#Context { color: #98A2B3; font-size: 12px; }
QFrame[card="true"] { background: #FFFFFF; border: 1px solid #E4E7EC; border-radius: 14px; }
QFrame#HeroCard { background: #182230; border: none; border-radius: 18px; }
QLabel#HeroEyebrow { color: #9DB1FF; font-size: 11px; font-weight: 750; }
QLabel#HeroTitle { color: #FFFFFF; font-size: 28px; font-weight: 750; }
QLabel#HeroCopy { color: #B8C0CC; font-size: 14px; }
QFrame[taskCard="true"] { background: #FFFFFF; border: 1px solid #E4E7EC; border-radius: 14px; }
QFrame[taskCard="true"]:hover { border-color: #B9C2D0; background: #FCFCFD; }
QLabel[taskIndex="true"] { color: #4F6BED; font-size: 11px; font-weight: 750; }
QLabel[section="true"] { font-size: 16px; font-weight: 700; color: #182230; }
QLabel[muted="true"] { color: #667085; }
QLabel[metric="true"] { font-size: 23px; font-weight: 750; color: #182230; }
QLabel[pill="true"] { padding: 5px 10px; border-radius: 10px; font-size: 11px; font-weight: 700; }
QLabel[pill="true"][state="ok"] { background: #ECFDF3; color: #067647; }
QLabel[pill="true"][state="warn"] { background: #FFFAEB; color: #B54708; }
QLabel[pill="true"][state="current"] { background: #EEF2FF; color: #3E55C7; }
QLabel[pill="true"][state="neutral"] { background: #EAECF0; color: #475467; }
QLabel[pill="true"][state="error"] { background: #FEF3F2; color: #B42318; }
QLabel[step="true"] {
    padding: 9px 12px; border-radius: 9px; font-size: 11px; font-weight: 700;
    background: #F2F4F7; color: #667085; border: 1px solid transparent;
}
QLabel[step="true"][state="ok"] { background: #ECFDF3; color: #067647; }
QLabel[step="true"][state="current"] { background: #EEF2FF; color: #3E55C7; border-color: #C7D0FF; }
QLabel[step="true"][state="error"] { background: #FEF3F2; color: #B42318; }
QPushButton, QToolButton {
    background: #FFFFFF; border: 1px solid #D0D5DD; border-radius: 9px;
    min-height: 38px; padding: 0 14px; font-weight: 650;
}
QPushButton:hover, QToolButton:hover { border-color: #98A2B3; background: #F9FAFB; }
QPushButton:focus, QToolButton:focus { border: 1px solid #4F6BED; }
QPushButton:disabled, QToolButton:disabled { background: #F2F4F7; color: #98A2B3; border-color: #EAECF0; }
QPushButton[kind="primary"] { background: #4F6BED; color: #FFFFFF; border-color: #4F6BED; }
QPushButton[kind="primary"]:hover { background: #4059D0; border-color: #4059D0; }
QPushButton[kind="success"] { background: #087A5B; color: #FFFFFF; border-color: #087A5B; }
QPushButton[kind="success"]:hover { background: #066448; border-color: #066448; }
QPushButton[kind="danger"] { background: #B42318; color: #FFFFFF; border-color: #B42318; }
QPushButton[kind="primary"]:disabled, QPushButton[kind="success"]:disabled, QPushButton[kind="danger"]:disabled { background: #EAECF0; color: #98A2B3; border-color: #EAECF0; }
QPushButton[kind="hero"] { background: #FFFFFF; color: #182230; border: none; min-height: 42px; padding: 0 18px; }
QPushButton[kind="hero"]:hover { background: #EEF2FF; }
QLineEdit, QComboBox, QSpinBox {
    background: #FFFFFF; border: 1px solid #D0D5DD; border-radius: 9px;
    padding: 7px 10px; min-height: 24px; selection-background-color: #4F6BED;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover { border-color: #98A2B3; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #4F6BED; }
QComboBox::drop-down { border: none; width: 28px; }
QListWidget { background: #FFFFFF; border: 1px solid #E4E7EC; border-radius: 10px; padding: 5px; outline: none; }
QListWidget::item { padding: 9px 10px; border-radius: 7px; color: #475467; }
QListWidget::item:hover { background: #F2F4F7; }
QListWidget::item:selected { background: #EEF2FF; color: #344BC2; }
QListWidget#MappingFields { background: #F9FAFB; }
QListWidget#MappingFields::item { padding: 11px 10px; }
QCheckBox { spacing: 8px; }
QTextEdit { background: #101828; color: #D0D5DD; border: none; padding: 12px; font-family: "Menlo", "Consolas"; }
QFrame#DropZone { background: #F9FAFB; border: 1px dashed #98A2B3; border-radius: 14px; }
QFrame#DropZone:hover { border-color: #4F6BED; background: #F7F8FF; }
QLabel#DropIcon { color: #4F6BED; background: #EEF2FF; border-radius: 18px; font-size: 22px; font-weight: 500; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: #D0D5DD; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #98A2B3; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QProgressBar { border: none; border-radius: 3px; background: #EAECF0; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { border-radius: 3px; background: #4F6BED; }
QToolTip { background: #182230; color: #FFFFFF; border: none; padding: 6px; }
"""


class TaskWorker(QObject):
    """Runs a slow callable without freezing the Qt event loop."""

    finished = Signal(object)
    failed = Signal(object)

    def __init__(self, work):
        super().__init__()
        self.work = work

    @Slot()
    def run(self):
        try:
            self.finished.emit(self.work())
        except Exception as exc:  # the UI presents the error on the main thread
            self.failed.emit(exc)


class PathPicker(QWidget):
    pathChanged = Signal(str)

    def __init__(self, mode: str = "file", file_filter: str = "Todos (*.*)"):
        super().__init__(); self.mode = mode; self.file_filter = file_filter
        self.edit = QLineEdit(); self.edit.setPlaceholderText("Seleccionar...")
        self.edit.setClearButtonEnabled(True); self.edit.textChanged.connect(self.pathChanged); self.edit.textChanged.connect(self.edit.setToolTip)
        btn = QPushButton("Examinar"); btn.setToolTip("Buscar en el equipo")
        btn.clicked.connect(self.pick)
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        lay.addWidget(self.edit, 1); lay.addWidget(btn)
    def pick(self):
        if self.mode == "dir": value = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta")
        else: value, _ = QFileDialog.getOpenFileName(self, "Seleccionar archivo", filter=self.file_filter)
        if value: self.edit.setText(value)
    def text(self) -> str: return self.edit.text().strip()


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent); self.setProperty("card", True)


class MetricCard(Card):
    def __init__(self, title: str, value: str, caption: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 13, 16, 13); lay.setSpacing(2)
        t = QLabel(title.upper()); t.setProperty("muted", True); t.setStyleSheet("font-size:10px;font-weight:700;letter-spacing:1px;")
        self.value_label = QLabel(value); self.value_label.setProperty("metric", True)
        self.caption_label = QLabel(caption); self.caption_label.setProperty("muted", True); self.caption_label.setWordWrap(True)
        lay.addWidget(t); lay.addWidget(self.value_label); lay.addWidget(self.caption_label)
    def set_value(self, value: str, caption: str | None = None):
        self.value_label.setText(value)
        if caption is not None: self.caption_label.setText(caption)


class DropZone(QFrame):
    filesDropped = Signal(list)
    def __init__(self):
        super().__init__(); self.setObjectName("DropZone"); self.setAcceptDrops(True); self.setMinimumHeight(150)
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setSpacing(7); lay.setAlignment(Qt.AlignCenter)
        self.icon = QLabel("+"); self.icon.setObjectName("DropIcon"); self.icon.setFixedSize(36, 36); self.icon.setAlignment(Qt.AlignCenter)
        self.title = QLabel("Suelta aquí tus archivos")
        self.title.setStyleSheet("font-size:15px;font-weight:700;color:#182230;"); self.title.setAlignment(Qt.AlignCenter)
        self.sub = QLabel("Excel o CSV · puedes seleccionar varios a la vez")
        self.sub.setProperty("muted", True); self.sub.setAlignment(Qt.AlignCenter); self.sub.setWordWrap(True)
        lay.addWidget(self.icon, 0, Qt.AlignCenter); lay.addWidget(self.title); lay.addWidget(self.sub)
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(
            Path(u.toLocalFile()).suffix.lower() in {".xlsx", ".xls", ".csv", ".zip"}
            for u in event.mimeData().urls() if u.isLocalFile()
        ):
            event.acceptProposedAction()
    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.filesDropped.emit(files); event.acceptProposedAction()
    def set_files(self, files: list[str]):
        if files:
            count=len(files); self.title.setText(f"{count} encuesta{'s' if count != 1 else ''} cargada{'s' if count != 1 else ''}")
            self.icon.setText("✓")
            names = ", ".join(Path(x).name for x in files[:3])
            if len(files) > 3: names += f" y {len(files)-3} más"
            self.sub.setText(names)
        else:
            self.icon.setText("+")
            self.title.setText("Suelta aquí tus archivos")
            self.sub.setText("Excel o CSV · puedes seleccionar varios a la vez")


class StepLabel(QLabel):
    def __init__(self, number: int, text: str):
        super().__init__(f"{number}  {text}")
        self.setProperty("step", True)
        self.set_state("pending")

    def set_state(self, state: str):
        self.setProperty("state", state)
        self.style().unpolish(self); self.style().polish(self)


class SourceSelector(QWidget):
    """Safe column picker with optional multi-column matching."""

    valueChanged = Signal(list)

    def __init__(self, allow_multiple: bool = False, parent=None):
        super().__init__(parent); self.allow_multiple=allow_multiple; self.columns=[]; self._selected=[]; self._updating=False
        self.combo=QComboBox(); self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.combo.setMinimumContentsLength(18)
        self.combo.currentIndexChanged.connect(self._combo_changed)
        self.multi_btn=QToolButton(); self.multi_btn.setText("Combinar…"); self.multi_btn.setToolTip("Usar varias columnas del archivo para este campo"); self.multi_btn.setVisible(allow_multiple); self.multi_btn.clicked.connect(self._choose_multiple)
        lay=QHBoxLayout(self); lay.setContentsMargins(0,0,0,0); lay.setSpacing(6); lay.addWidget(self.combo,1); lay.addWidget(self.multi_btn)

    def set_options(self, columns: list[str], preferred: list[str] | None = None):
        self._updating=True; self.columns=list(columns); current=list(self._selected)
        ordered=[]
        for column in [*(preferred or []),*self.columns]:
            if column in self.columns and column not in ordered: ordered.append(column)
        self.combo.clear(); self.combo.addItem("— No existe en este archivo —",None)
        for column in ordered: self.combo.addItem(column,column)
        self._updating=False; self.set_value(current)

    def set_value(self, value):
        values=list(value) if isinstance(value,list) else ([value] if value else [])
        self._selected=[str(x) for x in values if str(x) in self.columns]
        self._updating=True
        if len(self._selected)==1:
            index=self.combo.findData(self._selected[0]); self.combo.setCurrentIndex(max(0,index))
        else:
            self.combo.setCurrentIndex(0)
        self._updating=False; self._update_tooltip()

    def value(self) -> list[str]:
        return list(self._selected)

    def _combo_changed(self, _index: int):
        if self._updating: return
        value=self.combo.currentData(); self._selected=[str(value)] if value else []; self._update_tooltip(); self.valueChanged.emit(self.value())

    def _update_tooltip(self):
        if len(self._selected)>1:
            self.combo.setItemText(0,f"— {len(self._selected)} columnas combinadas —")
            self.combo.setToolTip("Columnas combinadas: "+", ".join(self._selected)); self.multi_btn.setText(f"{len(self._selected)} columnas")
        else:
            self.combo.setItemText(0,"— No existe en este archivo —")
            self.combo.setToolTip(self._selected[0] if self._selected else "Este dato no existe en el archivo"); self.multi_btn.setText("Combinar…")

    def _choose_multiple(self):
        dialog=QDialog(self); dialog.setWindowTitle("Combinar columnas del archivo"); dialog.resize(480,520)
        layout=QVBoxLayout(dialog); help_text=QLabel("Marca todas las columnas que contienen este dato. Es útil cuando cada comuna tiene una columna de barrio diferente."); help_text.setWordWrap(True); help_text.setProperty("muted",True); layout.addWidget(help_text)
        choices=QListWidget(); choices.setSelectionMode(QAbstractItemView.NoSelection)
        for column in self.columns:
            item=QListWidgetItem(column); item.setFlags(item.flags()|Qt.ItemIsUserCheckable); item.setCheckState(Qt.Checked if column in self._selected else Qt.Unchecked); choices.addItem(item)
        layout.addWidget(choices,1); buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if dialog.exec()!=QDialog.Accepted: return
        self._selected=[choices.item(i).text() for i in range(choices.count()) if choices.item(i).checkState()==Qt.Checked]
        self._updating=True; self.combo.setCurrentIndex(self.combo.findData(self._selected[0]) if len(self._selected)==1 else 0); self._updating=False
        self._update_tooltip(); self.valueChanged.emit(self.value())


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("SurveyGINF", "SurveyGINF")
        self.setWindowTitle(f"Survey GINF · v{APP_VERSION}")
        self.resize(1440, 900); self.setMinimumSize(1040, 700)
        self.files: list[str] = []; self.current_df = None; self.current_detection = None
        self.current_fingerprint: str | None = None; self.current_semantic_signature: str | None = None
        self.arc = Survey123Service(); self.survey_ids: list[str] = []; self._arc_connected=False
        self.current_release_candidate: Path | None = None; self.current_review_packet: Path | None = None
        self._release_approved=False
        self._task_thread: QThread | None = None; self._task_worker: TaskWorker | None = None
        self._task_success_callback = None
        self._busy = False; self._preflight_status: str | None = None; self._batch_completed = False
        self._mapping_saved=False; self._syncing_files=False; self._continue_after_inventory=False
        self._builtin_territory = TerritoryResolver()
        self.setStyleSheet(APP_QSS)
        self._build_shell(); self._build_log_dock(); self._install_shortcuts()
        self._restore_settings(); self._update_ready_state()

    def _build_shell(self):
        root = QWidget(); root.setObjectName("AppRoot"); self.setCentralWidget(root)
        outer = QHBoxLayout(root); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        outer.addWidget(self._sidebar())
        right = QWidget(); rlay = QVBoxLayout(right); rlay.setContentsMargins(0,0,0,0); rlay.setSpacing(0)
        rlay.addWidget(self._topbar())
        self.pages = QStackedWidget();
        self.pages.addWidget(self._dashboard_page()); self.pages.addWidget(self._historical_page()); self.pages.addWidget(self._survey_page()); self.pages.addWidget(self._governance_page()); self.pages.addWidget(self._settings_page())
        rlay.addWidget(self.pages, 1); outer.addWidget(right, 1)
        self._select_page(0)

    def _install_shortcuts(self):
        shortcuts = [
            ("Ctrl+1", lambda: self._select_page(0)),
            ("Ctrl+2", lambda: self._select_page(1)),
            ("Ctrl+3", lambda: self._select_page(2)),
            ("Ctrl+4", lambda: self._select_page(3)),
            ("Ctrl+5", lambda: self._select_page(4)),
            ("Ctrl+O", self._select_files),
            ("Ctrl+L", lambda: self.log_dock.setVisible(not self.log_dock.isVisible())),
        ]
        self._shortcut_actions = []
        for sequence, callback in shortcuts:
            action = QAction(self); action.setShortcut(QKeySequence(sequence)); action.triggered.connect(callback)
            self.addAction(action); self._shortcut_actions.append(action)

    def _sidebar(self):
        side = QFrame(); side.setObjectName("Sidebar"); side.setFixedWidth(236)
        lay = QVBoxLayout(side); lay.setContentsMargins(16,20,16,16); lay.setSpacing(6)
        brand_row=QHBoxLayout(); brand_row.setSpacing(10)
        mark=QFrame(); mark.setObjectName("BrandMark"); mark.setFixedSize(38,38); ml=QVBoxLayout(mark); ml.setContentsMargins(0,0,0,0)
        mark_text=QLabel("S"); mark_text.setObjectName("BrandMarkText"); mark_text.setAlignment(Qt.AlignCenter); ml.addWidget(mark_text)
        brand_copy=QVBoxLayout(); brand_copy.setSpacing(0); brand = QLabel("Survey GINF"); brand.setObjectName("Brand"); sub = QLabel("Gestión de encuestas"); sub.setObjectName("BrandSub"); brand_copy.addWidget(brand); brand_copy.addWidget(sub)
        brand_row.addWidget(mark); brand_row.addLayout(brand_copy,1); lay.addLayout(brand_row); lay.addSpacing(24)
        section=QLabel("ESPACIO DE TRABAJO"); section.setObjectName("NavSection"); lay.addWidget(section); lay.addSpacing(3)
        self.nav_buttons=[]
        for i, text in enumerate(["  Inicio", "  Unificar archivos", "  Copiar Survey123", "  Revisiones", "  Ajustes"]):
            b=QPushButton(text); b.setProperty("nav", True); b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{text}  ·  Ctrl+{i + 1}")
            b.clicked.connect(lambda _=False, idx=i: self._select_page(idx)); self.nav_buttons.append(b); lay.addWidget(b)
        lay.addStretch()
        cat = self._builtin_territory.catalog_summary()
        status=QFrame(); status.setObjectName("SidebarStatus"); st=QVBoxLayout(status); st.setContentsMargins(12,11,12,11); st.setSpacing(3)
        status_title=QLabel("Catálogo listo"); status_title.setObjectName("SidebarStatusTitle")
        status_copy=QLabel(f"{cat['barrios_veredas']} barrios y veredas\n{cat['comunas_corregimientos_con_nombre']} comunas y corregimientos"); status_copy.setObjectName("SidebarStatusCopy"); status_copy.setWordWrap(True)
        st.addWidget(status_title); st.addWidget(status_copy); lay.addWidget(status); lay.addSpacing(5)
        logbtn=QPushButton("  Registro técnico"); logbtn.setProperty("nav", True); logbtn.setToolTip("Mostrar u ocultar · Ctrl+L"); logbtn.clicked.connect(lambda: self.log_dock.setVisible(not self.log_dock.isVisible()) if hasattr(self,'log_dock') else None); lay.addWidget(logbtn)
        return side

    def _topbar(self):
        top=QFrame(); top.setObjectName("TopBar"); top.setFixedHeight(58)
        lay=QHBoxLayout(top); lay.setContentsMargins(28,9,28,9); lay.setSpacing(10)
        self.page_title=QLabel("Survey GINF  /  Inicio"); self.page_title.setObjectName("PageTitle"); lay.addWidget(self.page_title)
        self.header_context=QLabel(""); self.header_context.setObjectName("Context"); self.header_context.hide(); lay.addStretch()
        self.task_progress=QProgressBar(); self.task_progress.setRange(0,0); self.task_progress.setFixedWidth(120); self.task_progress.setTextVisible(False); self.task_progress.hide(); lay.addWidget(self.task_progress)
        self.status_message=QLabel("Sistema listo"); self.status_message.setProperty("pill", True); self._set_pill(self.status_message,"neutral"); lay.addWidget(self.status_message)
        return top

    def _build_log_dock(self):
        self.log_dock=QDockWidget("Registro técnico", self); self.log_dock.setAllowedAreas(Qt.BottomDockWidgetArea); self.log_dock.setFeatures(QDockWidget.DockWidgetClosable|QDockWidget.DockWidgetMovable)
        self.log=QTextEdit(); self.log.setReadOnly(True); self.log_dock.setWidget(self.log); self.addDockWidget(Qt.BottomDockWidgetArea,self.log_dock); self.log_dock.hide()

    def _page(self, content: QWidget) -> QScrollArea:
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(content); return scroll

    def _page_header(self, title: str, subtitle: str) -> tuple[QWidget,QVBoxLayout]:
        w=QWidget(); lay=QVBoxLayout(w); lay.setContentsMargins(32,28,32,34); lay.setSpacing(18)
        t=QLabel(title); t.setStyleSheet("font-size:27px;font-weight:750;color:#182230;")
        s=QLabel(subtitle); s.setProperty("muted",True); s.setWordWrap(True); s.setMaximumWidth(940)
        lay.addWidget(t); lay.addWidget(s); return w,lay

    def _section_title(self, text: str, sub: str | None = None):
        wrap=QWidget(); l=QVBoxLayout(wrap); l.setContentsMargins(0,0,0,0); l.setSpacing(2)
        a=QLabel(text); a.setProperty("section",True); l.addWidget(a)
        if sub:
            b=QLabel(sub); b.setProperty("muted",True); b.setWordWrap(True); l.addWidget(b)
        return wrap

    def _dashboard_page(self):
        w,lay=self._page_header("Tu espacio de trabajo", "Organiza encuestas de distintas fuentes con un recorrido claro y seguro.")
        hero=QFrame(); hero.setObjectName("HeroCard"); hl=QHBoxLayout(hero); hl.setContentsMargins(30,26,30,26); hl.setSpacing(24)
        hero_copy=QVBoxLayout(); hero_copy.setSpacing(7); eyebrow=QLabel("FLUJO RECOMENDADO"); eyebrow.setObjectName("HeroEyebrow")
        title=QLabel("Convierte archivos distintos\nen datos consistentes"); title.setObjectName("HeroTitle")
        desc=QLabel("Carga tus Excel o CSV, confirma las correspondencias y crea resultados listos para usar. Tus archivos originales permanecen intactos."); desc.setObjectName("HeroCopy"); desc.setWordWrap(True); desc.setMaximumWidth(680)
        hero_copy.addWidget(eyebrow); hero_copy.addWidget(title); hero_copy.addWidget(desc); hl.addLayout(hero_copy,1)
        start=QPushButton("Unificar archivos  →"); start.setProperty("kind","hero"); start.setCursor(Qt.PointingHandCursor); start.clicked.connect(lambda:self._select_page(1)); hl.addWidget(start,0,Qt.AlignVCenter); lay.addWidget(hero)

        task_title=self._section_title("¿Qué quieres hacer?", "Elige una opción; cada tarea tiene su propio recorrido."); lay.addWidget(task_title)
        row=QHBoxLayout(); row.setSpacing(12)
        tasks=[
            ("01", "Unificar archivos", "Combina Excel y CSV aunque sus columnas tengan nombres diferentes.", 1, "Abrir asistente"),
            ("02", "Copiar Survey123", "Prepara una copia estandarizada sin modificar la encuesta original.", 2, "Configurar copia"),
            ("03", "Revisar cambios", "Continúa correcciones pendientes y conserva una trazabilidad completa.", 3, "Ver revisiones"),
        ]
        for number,task,copy,idx,action in tasks:
            card=QFrame(); card.setProperty("taskCard",True); cl=QVBoxLayout(card); cl.setContentsMargins(20,18,20,18); cl.setSpacing(8)
            marker=QLabel(number); marker.setProperty("taskIndex",True); heading=QLabel(task); heading.setProperty("section",True); body=QLabel(copy); body.setProperty("muted",True); body.setWordWrap(True)
            button=QPushButton(action+"  →"); button.setCursor(Qt.PointingHandCursor); button.clicked.connect(lambda _=False,x=idx:self._select_page(x))
            cl.addWidget(marker); cl.addWidget(heading); cl.addWidget(body); cl.addStretch(); cl.addWidget(button); row.addWidget(card,1)
        lay.addLayout(row)

        status_title=self._section_title("Estado del sistema"); lay.addWidget(status_title)
        grid=QGridLayout(); grid.setSpacing(10)
        cat=self._builtin_territory.catalog_summary()
        self.metric_files=MetricCard("Archivos cargados", "0", "ninguna encuesta en curso")
        self.metric_catalog=MetricCard("Territorios", str(cat['barrios_veredas']), "barrios y veredas disponibles")
        self.metric_arcgis=MetricCard("ArcGIS", "—", "sin conexión activa")
        self.metric_version=MetricCard("Aplicación", APP_VERSION, "versión instalada")
        for i,c in enumerate([self.metric_files,self.metric_catalog,self.metric_arcgis,self.metric_version]): grid.addWidget(c,0,i)
        lay.addLayout(grid); lay.addStretch()
        return self._page(w)

    def _historical_page(self):
        w,lay=self._page_header("Unifica tus archivos", "Un asistente te acompaña desde los archivos originales hasta los resultados listos.")
        wizard=Card(); wizard.setObjectName("WizardCard"); wl=QVBoxLayout(wizard); wl.setContentsMargins(24,20,24,20); wl.setSpacing(16)
        steps=QHBoxLayout(); steps.setSpacing(8); self.hist_steps=[]
        for number,text in enumerate(["Archivos","Correspondencias","Comprobación","Resultados"],1):
            step=StepLabel(number,text); self.hist_steps.append(step); steps.addWidget(step,1)
        wl.addLayout(steps)
        self.history_stack=QStackedWidget(); wl.addWidget(self.history_stack,1)

        # Paso 1: archivos y salida.
        files_page=QWidget(); fp=QVBoxLayout(files_page); fp.setContentsMargins(0,8,0,0); fp.setSpacing(12)
        fp.addWidget(self._section_title("Agrega los archivos que quieres unificar", "Puedes mezclar Excel y CSV. No se modificará ningún archivo original."))
        self.drop_zone=DropZone(); self.drop_zone.filesDropped.connect(self._accept_files); fp.addWidget(self.drop_zone)
        self.file_list=QListWidget(); self.file_list.setMaximumHeight(150); self.file_list.setSelectionMode(QAbstractItemView.ExtendedSelection); self.file_list.itemSelectionChanged.connect(self._update_action_states); self.file_list.itemDoubleClicked.connect(lambda _item:self._open_mapping_for_selected()); self.file_list.setToolTip("Selecciona archivos para quitarlos. Doble clic abre sus correspondencias."); self.file_list.hide(); fp.addWidget(self.file_list)
        file_actions=QHBoxLayout(); self.add_files_btn=QPushButton("Agregar archivos"); self.add_files_btn.setProperty("kind","primary"); self.add_files_btn.clicked.connect(self._select_files); self.remove_files_btn=QPushButton("Quitar"); self.remove_files_btn.setToolTip("Quitar de la lista los archivos seleccionados"); self.remove_files_btn.clicked.connect(self._remove_selected_files); self.clear_files_btn=QPushButton("Vaciar"); self.clear_files_btn.setToolTip("Vaciar la lista completa"); self.clear_files_btn.clicked.connect(self._clear_files); self.files_label=QLabel("Todavía no hay archivos"); self.files_label.setProperty("muted",True); self.inventory_btn=QPushButton("Ver estructuras"); self.inventory_btn.setToolTip("Agrupar los archivos que tienen las mismas columnas"); self.inventory_btn.clicked.connect(self._inventory_structures); file_actions.addWidget(self.add_files_btn); file_actions.addWidget(self.remove_files_btn); file_actions.addWidget(self.clear_files_btn); file_actions.addWidget(self.files_label); file_actions.addStretch(); file_actions.addWidget(self.inventory_btn); fp.addLayout(file_actions)
        output=QFrame(); output.setProperty("card",True); og=QGridLayout(output); og.setContentsMargins(18,14,18,14); og.addWidget(self._section_title("Carpeta para los resultados","La aplicación la creará si todavía no existe."),0,0,1,4); self.out_path=PathPicker(mode="dir"); og.addWidget(self.out_path,1,0,1,3); open_out=QPushButton("Abrir carpeta"); open_out.clicked.connect(self._open_output_folder); og.addWidget(open_out,1,3)
        self.input_crs=QComboBox(); self.input_crs.setEditable(True); self.input_crs.addItems(["AUTO","EPSG:9377","EPSG:3116","EPSG:6257","EPSG:11116","EPSG:21897"]); self.coord_authority=QComboBox(); self.coord_authority.addItems(["AUTO","WGS84","PROJECTED"]); self.workers=QSpinBox(); self.workers.setRange(1,max(1,min(32,os.cpu_count() or 1))); self.workers.setValue(min(4,self.workers.maximum())); self.keep_original=QCheckBox(); self.keep_original.setChecked(True); self.keep_original.hide(); self.manzana_aplica=QCheckBox("Los archivos contienen manzana catastral"); self.require_approved=QCheckBox("Crear resultados solo con correspondencias revisadas"); self.require_approved.setChecked(True); self.resume_batch=QCheckBox("Reutilizar resultados que no cambiaron"); self.resume_batch.setChecked(True)
        preservation=QLabel("✓  Protección de datos activa · se conservarán las columnas, una hoja original y una copia íntegra de cada archivo"); preservation.setWordWrap(True); preservation.setStyleSheet("color:#067647;font-weight:650;padding:5px 2px;"); og.addWidget(preservation,2,0,1,4)
        self.technical_toggle=QPushButton("Mostrar opciones técnicas"); self.technical_toggle.setCheckable(True); og.addWidget(self.technical_toggle,3,0,1,2); self.advanced_historical=QWidget(); adv=QGridLayout(self.advanced_historical); adv.setContentsMargins(0,4,0,0); adv.addWidget(QLabel("Sistema de coordenadas X/Y"),0,0); adv.addWidget(QLabel("Tipo de coordenadas"),0,1); adv.addWidget(QLabel("Procesos paralelos"),0,2); adv.addWidget(self.input_crs,1,0); adv.addWidget(self.coord_authority,1,1); adv.addWidget(self.workers,1,2); adv.addWidget(self.manzana_aplica,2,0); adv.addWidget(self.require_approved,2,1); adv.addWidget(self.resume_batch,3,0); self.advanced_historical.hide(); og.addWidget(self.advanced_historical,4,0,1,4); self.technical_toggle.toggled.connect(self._toggle_technical_options); fp.addWidget(output); fp.addStretch(); self.history_stack.addWidget(files_page)

        # Paso 2: editor maestro-detalle de correspondencias.
        mapping_page=QWidget(); mp=QVBoxLayout(mapping_page); mp.setContentsMargins(0,8,0,0); mp.setSpacing(12)
        mp.addWidget(self._section_title("Revisa qué columna corresponde a cada dato", "La propuesta automática es editable. Si un dato no existe, déjalo sin asignar.")); self.mapping_context=QLabel("Selecciona un archivo y genera una propuesta."); self.mapping_context.setProperty("muted",True); mp.addWidget(self.mapping_context)
        mapping_controls=QHBoxLayout(); self.history_file_combo=QComboBox(); self.history_file_combo.setMinimumWidth(240); self.history_file_combo.currentIndexChanged.connect(self._mapping_file_changed); mapping_controls.addWidget(self.history_file_combo,1); self.analyze_btn=QPushButton("Detectar columnas"); self.analyze_btn.setProperty("kind","primary"); self.analyze_btn.clicked.connect(self._preview_mapping); mapping_controls.addWidget(self.analyze_btn); mp.addLayout(mapping_controls)
        self.mapping_summary=QLabel("Todavía no hay una propuesta para revisar."); self.mapping_summary.setProperty("pill",True); self._set_pill(self.mapping_summary,"neutral"); mp.addWidget(self.mapping_summary)
        editor=QHBoxLayout(); editor.setSpacing(14); self.mapping_field_list=QListWidget(); self.mapping_field_list.setObjectName("MappingFields"); self.mapping_field_list.setFixedWidth(250); self.mapping_field_list.currentRowChanged.connect(self._show_mapping_field); editor.addWidget(self.mapping_field_list)
        detail=QFrame(); detail.setProperty("card",True); dl=QVBoxLayout(detail); dl.setContentsMargins(22,18,22,18); dl.setSpacing(12); self.mapping_field_counter=QLabel("Dato 1 de 13"); self.mapping_field_counter.setProperty("muted",True); dl.addWidget(self.mapping_field_counter); self.mapping_field_title=QLabel(""); self.mapping_field_title.setStyleSheet("font-size:20px;font-weight:750;color:#102A43;"); dl.addWidget(self.mapping_field_title); self.mapping_field_description=QLabel(""); self.mapping_field_description.setWordWrap(True); self.mapping_field_description.setProperty("muted",True); dl.addWidget(self.mapping_field_description)
        dl.addWidget(QLabel("¿Qué columna de tu archivo contiene este dato?")); self.mapping_selector_stack=QStackedWidget(); self.mapping_selectors=[]
        for i,spec in enumerate(STANDARD_FIELDS):
            self.mapping_field_list.addItem(FIELD_LABELS[spec.name]); selector=SourceSelector(allow_multiple=spec.name=="cod_bar"); selector.valueChanged.connect(lambda _values,row=i:self._mapping_source_changed(row)); self.mapping_selectors.append(selector); self.mapping_selector_stack.addWidget(selector)
        dl.addWidget(self.mapping_selector_stack); self.mapping_status_detail=QLabel("Sin analizar"); self.mapping_status_detail.setProperty("pill",True); self._set_pill(self.mapping_status_detail,"neutral"); dl.addWidget(self.mapping_status_detail)
        example_title=QLabel("Ejemplos encontrados"); example_title.setStyleSheet("font-weight:700;"); dl.addWidget(example_title); self.mapping_examples_detail=QLabel("—"); self.mapping_examples_detail.setWordWrap(True); dl.addWidget(self.mapping_examples_detail); reason_title=QLabel("Por qué se propone"); reason_title.setStyleSheet("font-weight:700;"); dl.addWidget(reason_title); self.mapping_reason_detail=QLabel("Genera una propuesta para ver la evidencia."); self.mapping_reason_detail.setWordWrap(True); self.mapping_reason_detail.setProperty("muted",True); dl.addWidget(self.mapping_reason_detail); dl.addStretch(); field_nav=QHBoxLayout(); previous=QPushButton("← Dato anterior"); previous.clicked.connect(lambda:self._move_mapping_field(-1)); following=QPushButton("Dato siguiente →"); following.clicked.connect(lambda:self._move_mapping_field(1)); field_nav.addWidget(previous); field_nav.addStretch(); field_nav.addWidget(following); dl.addLayout(field_nav); editor.addWidget(detail,1); mp.addLayout(editor,1)
        mapping_actions=QHBoxLayout(); redetect=QPushButton("Reiniciar propuesta"); redetect.clicked.connect(self._preview_mapping); check=QPushButton("Comprobar correspondencias"); check.clicked.connect(lambda:self._validate_mapping_ui(True)); self.approve_recipe_btn=QPushButton("Guardar y continuar"); self.approve_recipe_btn.setProperty("kind","success"); self.approve_recipe_btn.clicked.connect(self._save_current_recipe); mapping_actions.addWidget(redetect); mapping_actions.addStretch(); mapping_actions.addWidget(check); mapping_actions.addWidget(self.approve_recipe_btn); mp.addLayout(mapping_actions); self.mapping_example_values=["—"]*len(STANDARD_FIELDS); self.mapping_status_values=["Sin analizar"]*len(STANDARD_FIELDS); self.mapping_reason_values=["Genera una propuesta para ver la evidencia."]*len(STANDARD_FIELDS); self.mapping_field_list.setCurrentRow(0); self.history_stack.addWidget(mapping_page)

        # Paso 3: comprobación previa.
        validation_page=QWidget(); vp=QVBoxLayout(validation_page); vp.setContentsMargins(40,42,40,42); vp.setSpacing(16); vp.addWidget(self._section_title("Comprueba el lote antes de crear resultados", "Revisaremos archivos, correspondencias y reglas sin modificar los datos originales.")); self.validation_state=QLabel("Pendiente"); self.validation_state.setProperty("pill",True); self._set_pill(self.validation_state,"neutral"); vp.addWidget(self.validation_state); self.validation_details=QLabel("Cuando estés listo, ejecuta la comprobación. Verás cuántos archivos pueden procesarse y cuáles necesitan atención."); self.validation_details.setWordWrap(True); self.validation_details.setProperty("muted",True); vp.addWidget(self.validation_details); self.preflight_btn=QPushButton("Comprobar ahora"); self.preflight_btn.setProperty("kind","primary"); self.preflight_btn.clicked.connect(self._preflight_batch); vp.addWidget(self.preflight_btn,0,Qt.AlignLeft); vp.addStretch(); self.history_stack.addWidget(validation_page)

        # Paso 4: resultados.
        result_page=QWidget(); rp=QVBoxLayout(result_page); rp.setContentsMargins(40,42,40,42); rp.setSpacing(16); rp.addWidget(self._section_title("Crea los archivos unificados", "Los resultados se guardan en una carpeta nueva; tus fuentes permanecen intactas.")); self.result_state=QLabel("Listo para comenzar"); self.result_state.setProperty("pill",True); self._set_pill(self.result_state,"neutral"); rp.addWidget(self.result_state); self.result_details=QLabel("La comprobación debe terminar sin bloqueos antes de crear resultados."); self.result_details.setWordWrap(True); self.result_details.setProperty("muted",True); rp.addWidget(self.result_details); result_actions=QHBoxLayout(); self.run_batch_btn=QPushButton("Crear resultados"); self.run_batch_btn.setProperty("kind","primary"); self.run_batch_btn.clicked.connect(self._run_batch); result_actions.addWidget(self.run_batch_btn); open_results=QPushButton("Abrir carpeta de resultados"); open_results.clicked.connect(self._open_output_folder); result_actions.addWidget(open_results); result_actions.addStretch(); rp.addLayout(result_actions); rp.addStretch(); self.history_stack.addWidget(result_page)

        footer=QHBoxLayout(); self.history_back_btn=QPushButton("← Atrás"); self.history_back_btn.clicked.connect(lambda:self._set_history_step(self.history_stack.currentIndex()-1)); self.next_step_label=QLabel("Agrega al menos un archivo para continuar."); self.next_step_label.setProperty("muted",True); self.history_next_btn=QPushButton("Continuar →"); self.history_next_btn.setProperty("kind","primary"); self.history_next_btn.clicked.connect(self._history_next); footer.addWidget(self.history_back_btn); footer.addWidget(self.next_step_label,1); footer.addWidget(self.history_next_btn); wl.addLayout(footer); lay.addWidget(wizard); lay.addStretch()
        self.historical_action_buttons=[self.inventory_btn,self.analyze_btn,self.preflight_btn,self.run_batch_btn]; self.out_path.pathChanged.connect(self._update_action_states); self._set_history_step(0)
        return self._page(w)

    def _survey_page(self):
        w,lay=self._page_header("Crear una copia de Survey123", "Conecta con ArcGIS, elige una encuesta y prepara una copia estandarizada. La original nunca se modifica.")
        auth=Card(); al=QGridLayout(auth); al.setContentsMargins(20,18,20,18); al.addWidget(self._section_title("Conexión ArcGIS", "La contraseña nunca se escribe en logs ni en la bitácora."),0,0,1,4)
        self.portal=QLineEdit("https://www.arcgis.com"); self.profile=QLineEdit(); self.username=QLineEdit(); self.password=QLineEdit(); self.password.setEchoMode(QLineEdit.Password); self.save_profile=QCheckBox("Guardar perfil seguro (keyring)")
        password_wrap=QWidget(); pwl=QHBoxLayout(password_wrap); pwl.setContentsMargins(0,0,0,0); pwl.setSpacing(6); pwl.addWidget(self.password,1)
        self.show_password_btn=QToolButton(); self.show_password_btn.setText("Mostrar"); self.show_password_btn.setCheckable(True); self.show_password_btn.setToolTip("Mostrar u ocultar la contraseña"); self.show_password_btn.toggled.connect(self._toggle_password); pwl.addWidget(self.show_password_btn)
        al.addWidget(QLabel("Portal"),1,0); al.addWidget(QLabel("Perfil"),1,1); al.addWidget(QLabel("Usuario"),1,2); al.addWidget(QLabel("Contraseña"),1,3); al.addWidget(self.portal,2,0); al.addWidget(self.profile,2,1); al.addWidget(self.username,2,2); al.addWidget(password_wrap,2,3); al.addWidget(self.save_profile,3,0,1,2)
        self.login_btn=QPushButton("Conectar y listar Surveys"); self.login_btn.setProperty("kind","primary"); self.login_btn.clicked.connect(self._login); self.login_status=QLabel("Sin conexión"); self.login_status.setProperty("pill",True); self._set_pill(self.login_status,"neutral"); al.addWidget(self.login_btn,3,2); al.addWidget(self.login_status,3,3); lay.addWidget(auth)
        cfg=Card(); cf=QGridLayout(cfg); cf.setContentsMargins(20,18,20,18); cf.addWidget(self._section_title("Survey fuente y perfil de captura", "El original nunca se modifica."),0,0,1,4)
        self.survey_combo=QComboBox(); self.new_title=QLineEdit(); self.online_folder=QLineEdit(); self.online_manzana=QCheckBox("Manzana catastral aplica"); self.capture_target=QComboBox(); self.capture_target.addItems(["HYBRID","MOBILE","WEB"]); self.public_survey=QCheckBox("Survey público · postprocesar EPSG:9377"); self.gps_accuracy=QLineEdit(); self.gps_accuracy.setPlaceholderText("Ej. 10 m"); self.gps_accuracy_block=QCheckBox("Bloquear si supera umbral")
        cf.addWidget(QLabel("Survey fuente"),1,0); cf.addWidget(QLabel("Nuevo título"),1,2); cf.addWidget(self.survey_combo,2,0,1,2); cf.addWidget(self.new_title,2,2,1,2); cf.addWidget(QLabel("Carpeta ArcGIS"),3,0); cf.addWidget(QLabel("Perfil de captura"),3,1); cf.addWidget(QLabel("Umbral GPS"),3,2); cf.addWidget(self.online_folder,4,0); cf.addWidget(self.capture_target,4,1); cf.addWidget(self.gps_accuracy,4,2); cf.addWidget(self.gps_accuracy_block,4,3); cf.addWidget(self.online_manzana,5,0,1,2); cf.addWidget(self.public_survey,5,2,1,2); lay.addWidget(cfg)
        flow=Card(); fl=QVBoxLayout(flow); fl.setContentsMargins(20,18,20,18); fl.addWidget(self._section_title("Pasos para crear la copia", "Primero comprueba la encuesta; después prepara, autoriza y publica la copia.")); action_grid=QGridLayout(); action_grid.setSpacing(8)
        self.survey_action_buttons=[]
        for i,(txt,slot,kind) in enumerate([("Ver encuestas disponibles",self._scan_portfolio,"default"),("1 · Comprobar encuesta",self._preflight_online_copy,"default"),("2 · Preparar copia",self._prepare_release_candidate,"primary"),("3 · Autorizar copia",self._approve_release_candidate,"success"),("4 · Publicar copia",self._publish_release_candidate,"success")]):
            b=QPushButton(txt); b.setProperty("kind",kind); b.clicked.connect(slot); action_grid.addWidget(b,i//3,i%3); self.survey_action_buttons.append(b)
        fl.addLayout(action_grid); lay.addWidget(flow); lay.addStretch(); return self._page(w)

    def _governance_page(self):
        w,lay=self._page_header("Revisiones y trazabilidad", "Propón correcciones, solicita autorización y aplícalas sin sobrescribir el resultado original.")
        status=Card(); sl=QHBoxLayout(status); sl.setContentsMargins(20,18,20,18); left=QVBoxLayout(); left.addWidget(self._section_title("Integridad de la ejecución", "Verifica la cadena SHA-256 y exporta evidencia auditable.")); self.ledger_status=QLabel("Bitácora disponible después de ejecutar o aprobar decisiones."); self.ledger_status.setProperty("muted",True); left.addWidget(self.ledger_status); sl.addLayout(left,1)
        verify=QPushButton("Verificar cadena"); verify.clicked.connect(self._verify_ledger); export=QPushButton("Exportar JSONL"); export.clicked.connect(self._export_ledger); report=QPushButton("Reporte ejecutivo"); report.clicked.connect(self._generate_report); self.governance_output_buttons=[verify,export,report]; sl.addWidget(verify); sl.addWidget(export); sl.addWidget(report); lay.addWidget(status)
        review=Card(); rl=QVBoxLayout(review); rl.setContentsMargins(20,18,20,18); rl.addWidget(self._section_title("Control dual de correcciones", "Proponente y aprobador deben ser actores distintos en operación normal.")); form=QGridLayout(); self.review_proposer=QLineEdit(getpass.getuser()); self.review_approver=QLineEdit(); form.addWidget(QLabel("Proponente"),0,0); form.addWidget(QLabel("Aprobador"),0,1); form.addWidget(self.review_proposer,1,0); form.addWidget(self.review_approver,1,1); rl.addLayout(form); row=QHBoxLayout();
        self.review_action_buttons=[]
        for txt,slot,kind in [("1 · Proponer revisión",self._propose_review,"primary"),("2 · Aprobar paquete",self._approve_review,"success"),("3 · Aplicar aprobado",self._apply_review_packet,"success")]: b=QPushButton(txt); b.setProperty("kind",kind); b.clicked.connect(slot); row.addWidget(b); self.review_action_buttons.append(b)
        row.addStretch(); rl.addLayout(row); lay.addWidget(review); lay.addStretch(); return self._page(w)

    def _settings_page(self):
        w,lay=self._page_header("Ajustes avanzados", "No necesitas cambiar nada aquí para el uso normal. Estos ajustes son para administradores del proyecto.")
        cat=Card(); cl=QGridLayout(cat); cl.setContentsMargins(20,18,20,18); info=self._builtin_territory.catalog_summary(); valid=self._builtin_territory.catalog_validation(); cl.addWidget(self._section_title("Catálogo territorial incluido", "Fuente territorial utilizada automáticamente por toda la aplicación."),0,0,1,3)
        rows=[("Modo", "INTEGRADO"),("Versión",self._builtin_territory.catalog_version),("Comunas/corregimientos",str(info['comunas_corregimientos_con_nombre'])),("Barrios/veredas",str(info['barrios_veredas'])),("Huella",self._builtin_territory.catalog_fingerprint)]
        for i,(k,v) in enumerate(rows,1): cl.addWidget(QLabel(k),i,0); val=QLabel(v); val.setStyleSheet("font-weight:700;"); cl.addWidget(val,i,1)
        pill=QLabel("VALIDADO" if valid['ok'] else "BLOQUEADO"); pill.setProperty("pill",True); self._set_pill(pill,"ok" if valid['ok'] else "error"); cl.addWidget(pill,1,2); lay.addWidget(cat)
        adv=Card(); al=QGridLayout(adv); al.setContentsMargins(20,18,20,18); al.addWidget(self._section_title("Política y reglas avanzadas", "Solo cambia estos archivos si necesitas una política de proyecto distinta a los defaults auditados."),0,0,1,2)
        self.policy_path=PathPicker(file_filter="Política TOML (*.toml)"); self.rules_path=PathPicker(file_filter="Reglas TOML (*.toml)"); default_policy=Path(__file__).resolve().parent/"resources"/"policy_v7.toml"; default_rules=Path(__file__).resolve().parent/"resources"/"custom_rules_v7.toml"; self.policy_path.edit.setText(str(default_policy)); self.rules_path.edit.setText(str(default_rules)); al.addWidget(QLabel("Política"),1,0); al.addWidget(self.policy_path,1,1); al.addWidget(QLabel("Reglas adicionales"),2,0); al.addWidget(self.rules_path,2,1); lay.addWidget(adv); lay.addStretch(); return self._page(w)

    def _restore_settings(self):
        out=self.settings.value("output_dir",""); portal=self.settings.value("portal",""); workers=self.settings.value("workers",None)
        if out: self.out_path.edit.setText(str(out)); self.out_path.edit.setCursorPosition(0)
        if portal: self.portal.setText(str(portal))
        if workers:
            try: self.workers.setValue(int(workers))
            except Exception: pass
        geometry=self.settings.value("window_geometry")
        if geometry: self.restoreGeometry(geometry)
        try: page=max(0,min(4,int(self.settings.value("last_page",0))))
        except (TypeError,ValueError): page=0
        self._select_page(page)

    def _select_page(self, index: int):
        titles=["Inicio","Unificar archivos","Copiar Survey123","Revisiones","Ajustes"]
        self.pages.setCurrentIndex(index); self.page_title.setText(f"Survey GINF  /  {titles[index]}")
        for i,b in enumerate(self.nav_buttons): b.setProperty("active", i==index); b.style().unpolish(b); b.style().polish(b)

    def _toggle_password(self, visible: bool):
        self.password.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)
        self.show_password_btn.setText("Ocultar" if visible else "Mostrar")

    def _toggle_technical_options(self, visible: bool):
        self.advanced_historical.setVisible(visible)
        self.technical_toggle.setText("Ocultar opciones técnicas" if visible else "Mostrar opciones técnicas")

    def _set_history_step(self, index: int):
        index=max(0,min(3,index)); self.history_stack.setCurrentIndex(index)
        self.history_back_btn.setVisible(index>0); self.history_next_btn.setVisible(index<3)
        if index==0: self.next_step_label.setText("Agrega archivos y confirma la carpeta de resultados.")
        elif index==1: self.next_step_label.setText("Revisa las correspondencias y guárdalas para continuar.")
        elif index==2: self.next_step_label.setText("Ejecuta la comprobación antes de continuar.")
        else: self.next_step_label.setText("Crea los resultados cuando estés listo.")
        self._update_action_states()

    def _history_next(self):
        current=self.history_stack.currentIndex()
        if current==0:
            if not self.files or not self.out_path.text():
                self._error(ValueError("Agrega al menos un archivo y elige la carpeta de resultados.")); return
            self._continue_after_inventory=True; self._inventory_structures()
        elif current==1:
            if not self._all_structures_reviewed():
                self._error(ValueError("Revisa y guarda las correspondencias de todas las estructuras antes de continuar.")); return
            self._set_history_step(2)
        elif current==2:
            if self._preflight_status!="ok":
                self._error(ValueError("Completa la comprobación sin bloqueos antes de continuar.")); return
            self._set_history_step(3)

    def _open_mapping_for_selected(self):
        current=self.file_list.currentItem()
        if current is not None:
            index=self.history_file_combo.findData(current.data(Qt.UserRole)); self.history_file_combo.setCurrentIndex(max(0,index))
        self._set_history_step(1); self._preview_mapping()

    def _mapping_file_changed(self, _index: int):
        if self._syncing_files: return
        self.current_df=None; self.current_detection=None; self.current_fingerprint=None; self.current_semantic_signature=None; self._mapping_saved=False; self._preflight_status=None
        for row,selector in enumerate(self.mapping_selectors):
            selector.set_options([]); self.mapping_example_values[row]="—"; self.mapping_status_values[row]="Sin analizar"; self.mapping_reason_values[row]="Genera una propuesta para ver la evidencia."; self.mapping_field_list.item(row).setText(FIELD_LABELS[STANDARD_FIELDS[row].name])
        self.mapping_context.setText("Pulsa “Detectar columnas” para generar una propuesta para este archivo."); self.mapping_summary.setText("Pendiente de analizar."); self._set_pill(self.mapping_summary,"neutral"); self._update_action_states()
        self._show_mapping_field(max(0,self.mapping_field_list.currentRow()))

    def _populate_structure_combo(self, inventory):
        if inventory is None or inventory.empty: return
        current=self.history_file_combo.currentData(); self._syncing_files=True; self.history_file_combo.clear()
        group_key="structure_id" if "structure_id" in inventory.columns else "fingerprint"
        grouped=inventory.sort_values(["receta","archivo"]).groupby(group_key,sort=False)
        for number,(fingerprint,group) in enumerate(grouped,1):
            representative=str(group.iloc[0]["archivo"]); full=next((path for path in self.files if Path(path).name==representative),None)
            if full is None: continue
            count=len(group); reviewed=str(group.iloc[0]["receta"])=="APPROVED"; label=f"Estructura {number} · {count} archivo{'s' if count!=1 else ''} · {'revisada' if reviewed else 'pendiente'}"
            self.history_file_combo.addItem(label,full); self.history_file_combo.setItemData(self.history_file_combo.count()-1,str(fingerprint),Qt.UserRole+1)
        index=self.history_file_combo.findData(current); self.history_file_combo.setCurrentIndex(index if index>=0 else (0 if self.history_file_combo.count() else -1)); self._syncing_files=False

    def _show_mapping_field(self, row: int):
        if row<0 or row>=len(STANDARD_FIELDS): return
        spec=STANDARD_FIELDS[row]; self.mapping_selector_stack.setCurrentIndex(row); self.mapping_field_counter.setText(f"Dato {row+1} de {len(STANDARD_FIELDS)}"); self.mapping_field_title.setText(FIELD_LABELS[spec.name]); self.mapping_field_description.setText(FIELD_DESCRIPTIONS[spec.name]); self.mapping_examples_detail.setText(self.mapping_example_values[row]); self.mapping_reason_detail.setText(self.mapping_reason_values[row]); self.mapping_status_detail.setText(self.mapping_status_values[row]); self._set_pill(self.mapping_status_detail,"ok" if self.mapping_status_values[row].startswith(("Alta","Elegido")) else "warn" if self.mapping_status_values[row] not in {"Sin analizar","Sin asignar"} else "neutral")

    def _move_mapping_field(self, delta: int):
        row=self.mapping_field_list.currentRow(); self.mapping_field_list.setCurrentRow(max(0,min(len(STANDARD_FIELDS)-1,row+delta)))

    def _all_structures_reviewed(self) -> bool:
        pending=any("pendiente" in self.history_file_combo.itemText(i) for i in range(self.history_file_combo.count()))
        return self._mapping_saved and not pending

    def _reset_run_panels(self):
        if not hasattr(self,"validation_state"): return
        self.validation_state.setText("Pendiente"); self._set_pill(self.validation_state,"neutral"); self.validation_details.setText("Ejecuta la comprobación para saber qué archivos están listos y cuáles necesitan atención.")
        self.result_state.setText("Esperando comprobación"); self._set_pill(self.result_state,"neutral"); self.result_details.setText("La comprobación debe terminar sin bloqueos antes de crear resultados.")

    def _open_output_folder(self):
        text=self.out_path.text()
        if not text:
            self._error(ValueError("Selecciona primero una carpeta de salida.")); return
        path=Path(text); path.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _start_task(self, label: str, work, on_success):
        if self._busy:
            self._set_status("Hay una operación en curso", "warn"); return
        self._set_busy(True,label)
        thread=QThread(self); worker=TaskWorker(work); worker.moveToThread(thread)
        thread.started.connect(worker.run)

        self._task_success_callback=on_success
        worker.finished.connect(self._task_finished); worker.failed.connect(self._task_failed)
        worker.finished.connect(thread.quit); worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater); worker.failed.connect(worker.deleteLater); thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._release_task_refs)
        self._task_thread=thread; self._task_worker=worker; thread.start()

    @Slot(object)
    def _task_finished(self, result):
        callback=self._task_success_callback
        self._set_busy(False,"Sistema listo")
        try:
            if callback: callback(result)
        except Exception as exc: self._error(exc)

    @Slot(object)
    def _task_failed(self, exc):
        self._continue_after_inventory=False; self._set_busy(False,"No se pudo completar"); self._error(exc)

    def _release_task_refs(self):
        finished_thread=self.sender()
        if finished_thread is self._task_thread:
            self._task_thread=None; self._task_worker=None; self._task_success_callback=None

    def _set_busy(self, busy: bool, message: str):
        self._busy=busy; self.task_progress.setVisible(busy)
        self._set_status(message,"current" if busy else "neutral")
        self._update_action_states()

    def _set_status(self, text: str, state: str="neutral"):
        compact=text if len(text)<=52 else text[:49]+"…"
        self.status_message.setText(compact); self.status_message.setToolTip(text)
        self._set_pill(self.status_message,state)

    def _update_action_states(self):
        if not hasattr(self,"historical_action_buttons"): return
        available=not self._busy; has_files=bool(self.files); has_output=bool(self.out_path.text())
        self.add_files_btn.setEnabled(available)
        self.remove_files_btn.setEnabled(available and bool(self.file_list.selectedItems()))
        self.clear_files_btn.setEnabled(available and has_files)
        self.historical_action_buttons[0].setEnabled(available and has_files and has_output)
        self.historical_action_buttons[1].setEnabled(available and has_files)
        mappings_ready=self._all_structures_reviewed()
        self.historical_action_buttons[2].setEnabled(available and has_files and has_output and mappings_ready)
        self.historical_action_buttons[3].setEnabled(available and has_files and has_output and self._preflight_status == "ok")
        self.approve_recipe_btn.setEnabled(available and self.current_fingerprint is not None)
        current_step=self.history_stack.currentIndex(); can_continue=[has_files and has_output,mappings_ready,self._preflight_status=="ok",False][current_step]
        self.history_next_btn.setEnabled(available and can_continue); self.history_back_btn.setEnabled(available)
        complete=[has_files and has_output,mappings_ready,self._preflight_status=="ok",self._batch_completed]
        states=[]
        for index,is_complete in enumerate(complete):
            if index==2 and self._preflight_status=="error": states.append("error")
            elif index==current_step: states.append("current")
            elif is_complete: states.append("ok")
            else: states.append("pending")
        for step,state in zip(self.hist_steps,states): step.set_state(state)
        if not hasattr(self,"login_btn"): return
        self.login_btn.setEnabled(available)
        connected=self._arc_connected; has_survey=bool(self.survey_ids)
        self.survey_action_buttons[0].setEnabled(available and connected)
        self.survey_action_buttons[1].setEnabled(available and has_survey)
        self.survey_action_buttons[2].setEnabled(available and has_survey)
        self.survey_action_buttons[3].setEnabled(available and connected)
        self.survey_action_buttons[4].setEnabled(available and connected and (self.current_release_candidate is None or self._release_approved))
        for button in self.governance_output_buttons: button.setEnabled(available and has_output)
        self.review_action_buttons[0].setEnabled(available and has_output)
        self.review_action_buttons[1].setEnabled(available)
        self.review_action_buttons[2].setEnabled(available)

    def _ledger(self) -> GovernanceLedger:
        base = Path(self.out_path.text() or Path.cwd())
        return GovernanceLedger(base / ".survey_ginf" / "control_v7.sqlite")

    def _verify_ledger(self):
        try:
            ledger=self._ledger()

            def done(result):
                message=f"OK · {result.events} eventos" if result.ok else f"ALTERACIÓN/ERROR en {result.first_bad_event}: {result.reason}"
                self.ledger_status.setText(message); self._log("LEDGER: "+message); self._set_status("Cadena íntegra" if result.ok else "Cadena alterada","ok" if result.ok else "error")
                QMessageBox.information(self,"Auditoría V7",message)

            self._start_task("Verificando bitácora…",ledger.verify,done)
        except Exception as exc:
            self._error(exc)

    def _export_ledger(self):
        try:
            base = Path(self.out_path.text() or Path.cwd())
            ledger=self._ledger(); target=base/"BITACORA_GINF.jsonl"

            def done(path):
                self._log(f"Bitácora exportada: {path}"); self._set_status("Bitácora exportada","ok")
                QMessageBox.information(self,"Bitácora exportada",str(path))

            self._start_task("Exportando bitácora…",lambda: ledger.export_jsonl(target),done)
        except Exception as exc:
            self._error(exc)

    def _propose_review(self):
        try:
            if not self.out_path.text(): raise ValueError("Seleccione carpeta de salida.")
            queue = Path(self.out_path.text()) / "COLA_REVISION_GINF.xlsx"
            if not queue.exists(): raise FileNotFoundError(queue)
            note, ok = QInputDialog.getMultiLineText(self, "Nota del proponente", "Describa el alcance de las decisiones:")
            if not ok: return
            review_dir=Path(self.out_path.text())/"review"; proposer=self.review_proposer.text().strip() or getpass.getuser()

            def done(pkt):
                self.current_review_packet=pkt.directory; self._log(f"Paquete revisión: {pkt.status} {pkt.directory}"); self._set_status("Revisión propuesta","ok"); self._update_action_states()
                QMessageBox.information(self,"Paquete de revisión",f"{pkt.status}\n{pkt.directory}")

            self._start_task("Preparando revisión…",lambda: prepare_review_packet(queue,review_dir,proposer=proposer,note=note),done)
        except Exception as exc: self._error(exc)

    def _approve_review(self):
        try:
            if self.current_review_packet is None:
                folder = QFileDialog.getExistingDirectory(self, "Seleccionar REVIEW_PACKET")
                if not folder: return
                self.current_review_packet = Path(folder)
            approver = self.review_approver.text().strip()
            if not approver: raise ValueError("Indique aprobador.")
            note, ok = QInputDialog.getMultiLineText(self, "Aprobacion", "Justificacion del aprobador:")
            if not ok or not note.strip(): return
            packet=self.current_review_packet

            def done(path):
                self._log(f"Revisión aprobada: {path}"); self._set_status("Revisión aprobada","ok"); QMessageBox.information(self,"Aprobada",str(path))

            self._start_task("Aprobando revisión…",lambda: approve_review_packet(packet,approver=approver,note=note.strip()),done)
        except Exception as exc: self._error(exc)

    def _apply_review_packet(self):
        try:
            if self.current_review_packet is None:
                folder = QFileDialog.getExistingDirectory(self, "Seleccionar REVIEW_PACKET aprobado")
                if not folder: return
                self.current_review_packet = Path(folder)
            packet=self.current_review_packet; territory=self._territory(); policy=load_policy(self.policy_path.text() or None); ledger=self._ledger(); actor=self.review_approver.text().strip() or None

            def done(payload):
                result,receipt=payload; self._log(f"Paquete aplicado: {result.applied} correcciones; recibo {receipt}"); self._set_status("Revisión aplicada","ok")
                QMessageBox.information(self,"Revisión aplicada",str(receipt))

            self._start_task("Aplicando revisión…",lambda: apply_review_packet(packet,territory,policy=policy,ledger=ledger,actor=actor),done)
        except Exception as exc: self._error(exc)

    def _generate_report(self):
        try:
            if not self.out_path.text(): raise ValueError("Seleccione carpeta de salida.")
            out=self.out_path.text()

            def done(path):
                self._log(f"Reporte ejecutivo: {path}"); self._set_status("Reporte generado","ok")
                QMessageBox.information(self,"Reporte generado",str(path))

            self._start_task("Generando reporte…",lambda: generate_html_report(out),done)
        except Exception as exc:
            self._error(exc)

    def _territory(self) -> TerritoryResolver:
        territory = TerritoryResolver()
        info = territory.catalog_summary()
        validation = territory.catalog_validation()
        self._log(
            f"Catalogo integrado {territory.catalog_version} · {territory.catalog_fingerprint[:12]}: "
            f"{info['comunas_corregimientos_con_nombre']} comunas/corregimientos, "
            f"{info['barrios_veredas']} barrios/veredas | {'OK' if validation['ok'] else 'BLOQUEADO'}"
        )
        return territory

    def _recipe_store(self) -> RecipeStore:
        out = Path(self.out_path.text() or Path.cwd())
        return RecipeStore(out / ".survey_ginf_recipes")

    def _accept_files(self, files: list[str]):
        valid = []
        invalid = 0
        for f in files:
            p = Path(f)
            if p.suffix.lower() in {".xlsx", ".xls", ".csv", ".zip"} and p.exists():
                valid.append(str(p.resolve()))
            else:
                invalid += 1
        if not valid:
            if invalid: self._set_status("Formato no compatible", "warn")
            return
        before=len(self.files); self.files=list(dict.fromkeys([*self.files,*valid])); added=len(self.files)-before
        self._sync_file_list()
        if not self.out_path.text():
            self.out_path.edit.setText(str(Path(self.files[0]).parent / "salida_ginf"))
            self.out_path.edit.setCursorPosition(0)
        self.current_df=None; self.current_detection=None; self.current_fingerprint=None; self.current_semantic_signature=None; self._mapping_saved=False
        self.mapping_context.setText("Selecciona un archivo y genera una propuesta."); self.mapping_summary.setText("Todavía no hay una propuesta para revisar."); self._set_pill(self.mapping_summary,"neutral")
        self._preflight_status=None; self._batch_completed=False
        self._reset_run_panels()
        self._mapping_file_changed(self.history_file_combo.currentIndex())
        if invalid:
            self._set_status(f"{added} agregados · {invalid} omitidos", "warn")
        elif added:
            self._set_status(f"{added} archivo{'s' if added != 1 else ''} agregado{'s' if added != 1 else ''}", "ok")
        else:
            self._set_status("Los archivos ya estaban en el lote", "neutral")
        self._update_ready_state()

    def _sync_file_list(self):
        current=self.history_file_combo.currentData() if hasattr(self,"history_file_combo") else None
        self.file_list.clear()
        for path in self.files:
            item=QListWidgetItem(Path(path).name); item.setData(Qt.UserRole,path); item.setToolTip(path); self.file_list.addItem(item)
        if hasattr(self,"history_file_combo"):
            self._syncing_files=True; self.history_file_combo.clear()
            for path in self.files: self.history_file_combo.addItem(Path(path).name,path)
            index=self.history_file_combo.findData(current); self.history_file_combo.setCurrentIndex(index if index>=0 else (0 if self.files else -1)); self._syncing_files=False
        count=len(self.files); self.file_list.setVisible(bool(count)); self.file_list.setFixedHeight(min(116,12+34*count) if count else 0)
        self.drop_zone.setFixedHeight(80 if count else 112); self.drop_zone.setVisible(True)
        self.files_label.setText(f"{count} archivo{'s' if count != 1 else ''} en el lote")
        self.drop_zone.set_files(self.files); self.metric_files.set_value(str(count),"encuestas cargadas")

    def _remove_selected_files(self):
        selected={item.data(Qt.UserRole) for item in self.file_list.selectedItems()}
        if not selected: return
        self.files=[path for path in self.files if path not in selected]
        self.current_df=None; self.current_detection=None; self.current_fingerprint=None; self.current_semantic_signature=None; self._mapping_saved=False
        self.mapping_context.setText("Selecciona un archivo y genera una propuesta."); self.mapping_summary.setText("Todavía no hay una propuesta para revisar."); self._set_pill(self.mapping_summary,"neutral")
        self._preflight_status=None; self._batch_completed=False
        self._reset_run_panels()
        self._mapping_file_changed(self.history_file_combo.currentIndex())
        self._sync_file_list(); self._update_ready_state(); self._set_status(f"{len(selected)} archivo(s) retirado(s)","neutral")

    def _clear_files(self):
        self.files=[]; self.current_df=None; self.current_detection=None; self.current_fingerprint=None; self.current_semantic_signature=None; self._mapping_saved=False
        self.mapping_context.setText("Selecciona un archivo y genera una propuesta."); self.mapping_summary.setText("Todavía no hay una propuesta para revisar."); self._set_pill(self.mapping_summary,"neutral")
        self._preflight_status=None; self._batch_completed=False
        self._reset_run_panels()
        self._mapping_file_changed(self.history_file_combo.currentIndex())
        self._sync_file_list(); self._update_ready_state(); self._set_status("Lote limpiado","neutral")

    def _select_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Seleccionar encuestas", filter="Tablas y Shapefile ZIP (*.xlsx *.xls *.csv *.zip)")
        if files:
            self._accept_files(files)

    def _selected_source_file(self) -> str:
        if hasattr(self,"history_file_combo") and self.history_file_combo.currentData() in self.files:
            return self.history_file_combo.currentData()
        current=self.file_list.currentItem()
        if current is not None and current.data(Qt.UserRole) in self.files:
            return current.data(Qt.UserRole)
        if not self.files:
            raise ValueError("Seleccione al menos una encuesta.")
        return self.files[0]

    def _inventory_structures(self):
        try:
            if not self.files:
                raise ValueError("Seleccione al menos una encuesta.")
            if not self.out_path.text():
                raise ValueError("Seleccione la carpeta de salida.")
            territory=self._territory(); files=list(self.files); out=self.out_path.text(); recipes=self._recipe_store()

            def done(result):
                csv_path, _json_path, inv=result
                key = "structure_id" if "structure_id" in inv.columns else "fingerprint"
                unique = int(inv[key].nunique()) if not inv.empty else 0
                missing = int(inv.loc[inv["receta"] != "APPROVED", key].nunique()) if not inv.empty else 0
                self._populate_structure_combo(inv)
                self._log(f"Inventario: {len(inv)} archivos, {unique} estructuras; {missing} sin receta aprobada.")
                self._log(f"  -> {csv_path}")
                self._log(f"  -> {Path(out) / 'matriz_equivalencias_GINF.csv'}")
                self._log(f"  -> {Path(out) / 'evidencia_mapping_GINF.csv'}")
                self._set_status("Inventario terminado","ok")
                if self._continue_after_inventory:
                    self._continue_after_inventory=False; self._set_history_step(1); self._preview_mapping()
                else:
                    QMessageBox.information(self,"Resumen de estructuras",f"{len(inv)} archivo(s) agrupados en {unique} estructura(s).\nPendientes de revisar: {missing}.\n\n{csv_path.name}")

            self._log("Inventariando estructuras del lote…")
            self._start_task("Inventariando…",lambda: write_structure_inventory(files,out,recipes=recipes,territory=territory),done)
        except Exception as exc:
            self._error(exc)

    def _preview_mapping(self):
        try:
            if not self.files:
                raise ValueError("Seleccione al menos una encuesta.")
            source=self._selected_source_file(); recipes=self._recipe_store(); territory=self._territory()

            def work():
                df=read_table(source); det=detect_mapping(df); fp=schema_fingerprint(df.columns); sem=semantic_signature(df)
                record=recipes.load_record(fp, sem)
                if record and record.approved and (not record.semantic_signature or record.semantic_signature == sem):
                    recipe=record.recipe; confidence=record.confidence or det.confidence; notes=record.notes or det.notes; status="RECETA APROBADA"
                else:
                    recipe=det.recipe; confidence=det.confidence; notes=det.notes; status="DETECCIÓN AUTOMÁTICA · REQUIERE APROBACIÓN"
                evidence=None; risks=[]
                try:
                    evidence=mapping_evidence(df,territory=territory,top_n=5); risks=mapping_risk_summary(evidence)["risks"]
                except Exception: pass
                return df,det,fp,sem,recipe,confidence,notes,status,risks,evidence

            def done(result):
                df,det,fp,sem,recipe,confidence,notes,status,risks,evidence=result
                self.current_df=df; self.current_detection=det; self.current_fingerprint=fp; self.current_semantic_signature=sem
                self._mapping_saved=status=="RECETA APROBADA"
                self.mapping_context.setText(f"{Path(source).name} · {len(df):,} registros · estructura {fp[:12]}")
                self._fill_mapping(recipe,confidence,notes,evidence)
                if risks: self._log("INTELIGENCIA V7: "+"; ".join(risks))
                self.input_crs.setCurrentText(recipe.input_crs or "AUTO"); self.coord_authority.setCurrentText(recipe.coordinate_authority or "AUTO")
                self.keep_original.setChecked(True); self.manzana_aplica.setChecked(bool(recipe.manzana_aplica))
                self._log(f"Estructura {fp[:12]}: {len(df)} registros, {len(df.columns)} columnas | {status}.")
                if det.crs_candidates: self._log("CRS candidatos X/Y: "+", ".join(f"{x.crs} ({x.name})" for x in det.crs_candidates[:5]))
                for blocker in det.blockers: self._log(f"DETECCIÓN: {blocker}")
                self._set_status("Columnas relacionadas","ok"); self._set_history_step(1); self._update_action_states()

            self._log(f"Analizando {Path(source).name}…"); self._start_task("Analizando estructura…",work,done)
        except Exception as exc:
            self._error(exc)

    def _fill_mapping(self, recipe: MappingRecipe, confidence: dict, notes: dict, evidence=None):
        columns=[str(x) for x in self.current_df.columns] if self.current_df is not None else []
        for i, spec in enumerate(STANDARD_FIELDS):
            attr = MAP_ATTR[spec.name]
            val = getattr(recipe, attr)
            preferred=[]
            if evidence is not None and not evidence.empty:
                preferred=evidence.loc[evidence["campo_estandar"]==spec.name].sort_values("rank")["columna_fuente"].astype(str).tolist()
            selector=self.mapping_selectors[i]; selector.set_options(columns,preferred); selector.set_value(val)
            score=float(confidence.get(spec.name,0) or 0); self._refresh_mapping_row(i,score,notes.get(spec.name,""),manual=False)
        self._validate_mapping_ui(False)

    def _mapping_examples(self, sources: list[str]) -> str:
        if self.current_df is None or not sources: return "—"
        examples=[]
        for source in sources[:3]:
            if source not in self.current_df.columns: continue
            values=self.current_df[source].dropna().astype(str).loc[lambda s:s.str.strip()!=""].drop_duplicates().head(3).tolist()
            if values: examples.append(f"{source}: "+", ".join(x[:28] for x in values))
        return "  ·  ".join(examples) if examples else "Sin valores de ejemplo"

    def _refresh_mapping_row(self, row: int, score: float | None=None, reason: str="", manual: bool=True):
        sources=self.mapping_selectors[row].value(); examples=self._mapping_examples(sources)
        if not sources:
            status="Sin asignar"; detail="Se calculará cuando sea posible; de lo contrario quedará como dato ausente."
        elif manual:
            status="Elegido manualmente"; detail="Correspondencia seleccionada por el usuario."
        else:
            numeric=float(score or 0); status=("Alta" if numeric>=85 else "Revisar" if numeric>=60 else "Baja")+f" · {numeric:.0f}%"; detail=reason or "Propuesta automática"
        self.mapping_example_values[row]=examples; self.mapping_status_values[row]=status; self.mapping_reason_values[row]=reason if reason else detail
        prefix="✓" if sources else "—"; self.mapping_field_list.item(row).setText(f"{prefix}  {FIELD_LABELS[STANDARD_FIELDS[row].name]}")
        if self.mapping_field_list.currentRow()==row: self._show_mapping_field(row)

    def _mapping_source_changed(self, row: int):
        if self.current_df is None: return
        self._mapping_saved=False; self._preflight_status=None; self._refresh_mapping_row(row,manual=True); self._validate_mapping_ui(False); self._update_action_states()

    def _validate_mapping_ui(self, show_dialog: bool=False) -> bool:
        if self.current_df is None:
            if show_dialog: self._error(ValueError("Primero analiza un archivo para crear una propuesta."))
            return False
        assigned=sum(bool(selector.value()) for selector in self.mapping_selectors); total=len(STANDARD_FIELDS)
        missing=[FIELD_LABELS[spec.name] for spec,selector in zip(STANDARD_FIELDS,self.mapping_selectors) if not selector.value()]
        if missing:
            self.mapping_summary.setText(f"{assigned} de {total} datos relacionados · los demás se calcularán o quedarán como dato ausente"); self._set_pill(self.mapping_summary,"warn")
            message="Puedes guardar estas correspondencias. Cuando sea posible, la aplicación calculará coordenadas o identificadores. Los demás datos ausentes quedarán señalados como brecha histórica; nunca se inventarán.\n\nSin columna fuente: "+", ".join(missing)
        else:
            self.mapping_summary.setText(f"{assigned} de {total} datos relacionados · listo para guardar"); self._set_pill(self.mapping_summary,"ok"); message="Todas las correspondencias obligatorias tienen una columna fuente."
        if show_dialog: QMessageBox.information(self,"Comprobación de correspondencias",message)
        return True

    def _recipe_from_table(self) -> MappingRecipe:
        recipe = MappingRecipe(
            input_crs=self.input_crs.currentText().strip() or "AUTO",
            coordinate_authority=self.coord_authority.currentText().strip() or "AUTO",
            manzana_aplica=self.manzana_aplica.isChecked(),
            keep_original=True,
            sheet_name=str(self.current_df.attrs.get("source_sheet") or "AUTO") if self.current_df is not None else "AUTO",
        )
        for i, spec in enumerate(STANDARD_FIELDS):
            values=self.mapping_selectors[i].value()
            attr = MAP_ATTR[spec.name]
            if attr == "barrio_sources":
                setattr(recipe,attr,values)
            else:
                setattr(recipe,attr,values[0] if values else None)
        return recipe

    def _save_current_recipe(self):
        try:
            if not self.current_fingerprint or self.current_df is None:
                raise ValueError("Primero selecciona y analiza un archivo.")
            self._validate_mapping_ui(False)
            territory = self._territory()
            recipe = self._recipe_from_table()
            compatible_cols = set(self.current_df.columns)
            referenced = []
            for attr in MAP_ATTR.values():
                value = getattr(recipe, attr)
                referenced.extend(value if isinstance(value, list) else ([value] if value else []))
            missing = [x for x in referenced if x not in compatible_cols]
            if missing:
                raise ValueError("Estas columnas ya no existen en el archivo: " + ", ".join(missing))
            actor, ok = QInputDialog.getText(self, "Guardar correspondencias", "Nombre de la persona que revisó las correspondencias:", text=getpass.getuser())
            if not ok or not actor.strip():
                return
            approval_note, ok = QInputDialog.getMultiLineText(self, "Nota de revisión", "Describe brevemente qué comprobaste (columnas, ejemplos o datos ausentes):")
            if not ok or not approval_note.strip():
                return
            path = self._recipe_store().save(
                self.current_fingerprint,
                recipe,
                approved=True,
                semantic_signature=self.current_semantic_signature,
                catalog_fingerprint=territory.catalog_fingerprint,
                confidence=(self.current_detection.confidence if self.current_detection else None),
                notes=(self.current_detection.notes if self.current_detection else None),
                approved_by=actor.strip(),
                approval_note=approval_note.strip(),
            )
            record = self._recipe_store().load_record(self.current_fingerprint, self.current_semantic_signature)
            self._ledger().append("RECIPE_APPROVED", {
                "fingerprint": self.current_fingerprint,
                "semantic_signature": self.current_semantic_signature,
                "catalog_fingerprint": territory.catalog_fingerprint,
                "recipe_sha256": record.recipe_sha256 if record else None,
                "path": str(path),
                "note": approval_note.strip(),
            }, actor=actor.strip())
            self._mapping_saved=True; self._preflight_status=None; self._batch_completed=False
            self._log(f"CORRESPONDENCIAS GUARDADAS: {path}")
            self._set_status("Correspondencias guardadas","ok"); self._update_action_states()
            index=self.history_file_combo.currentIndex()
            if index>=0: self.history_file_combo.setItemText(index,self.history_file_combo.itemText(index).replace("pendiente","revisada"))
            pending=[i for i in range(self.history_file_combo.count()) if "pendiente" in self.history_file_combo.itemText(i)]
            if pending:
                QMessageBox.information(self,"Correspondencias guardadas",f"Se aplicarán a todos los archivos con esta estructura.\n\nQuedan {len(pending)} estructura(s) por revisar; abriremos la siguiente.")
                self.history_file_combo.setCurrentIndex(pending[0]); self._preview_mapping()
            else:
                QMessageBox.information(self,"Correspondencias guardadas","Todas las estructuras identificadas tienen correspondencias guardadas. Ahora comprobaremos el lote completo."); self._set_history_step(2)
        except Exception as exc:
            self._error(exc)

    def _preflight_batch(self):
        try:
            if not self.files or not self.out_path.text():
                raise ValueError("Seleccione encuestas y carpeta de salida.")
            territory=self._territory(); files=list(self.files); out=self.out_path.text(); recipes=self._recipe_store(); require=self.require_approved.isChecked()

            def done(result):
                csv_path,_json_path,frame=result; ready=int((frame["estado"]=="LISTO").sum()) if not frame.empty else 0; blocked=len(frame)-ready
                self._preflight_status="ok" if blocked==0 and ready>0 else "error"; self._batch_completed=False
                self.validation_state.setText("Todo listo" if blocked==0 else "Necesita atención"); self._set_pill(self.validation_state,"ok" if blocked==0 else "error"); self.validation_details.setText(f"{ready} archivo(s) listos · {blocked} con bloqueos. El detalle quedó guardado en {csv_path.name}.")
                self.result_state.setText("Listo para crear" if blocked==0 else "Bloqueado"); self._set_pill(self.result_state,"ok" if blocked==0 else "error"); self.result_details.setText("La comprobación terminó correctamente. Puedes crear los resultados." if blocked==0 else "Corrige los bloqueos y vuelve a comprobar antes de crear resultados.")
                self._log(f"Validación del lote: {ready} listos, {blocked} bloqueados/error -> {csv_path}")
                self._set_status("Lote listo" if blocked==0 else f"{blocked} bloqueo(s) encontrado(s)","ok" if blocked==0 else "error")
                self._update_action_states()
                QMessageBox.information(self,"Validación terminada",f"Listos: {ready}\nBloqueados/error: {blocked}\n\n{csv_path.name}")

            self._log("Validando el lote…"); self._start_task("Validando lote…",lambda: write_preflight_report(files,out,territory,recipes=recipes,require_approved_recipe=require),done)
        except Exception as exc:
            self._error(exc)

    def _run_batch(self):
        try:
            if not self.files or not self.out_path.text():
                raise ValueError("Seleccione encuestas y carpeta de salida.")
            territory=self._territory(); files=list(self.files); out=self.out_path.text(); recipes=self._recipe_store(); require=self.require_approved.isChecked(); ledger=self._ledger()
            policy=load_policy(self.policy_path.text() or None); rulepack=load_rulepack(self.rules_path.text() or None); resume=self.resume_batch.isChecked(); workers=self.workers.value()

            def done(result):
                csv_path,_json_path,manifest=result
                processed=int(manifest["estado_lote"].isin(["PROCESADO","REUTILIZADO_CACHE"]).sum()) if not manifest.empty else 0
                blocked=int((manifest["estado_lote"]=="BLOQUEADO/ERROR").sum()) if not manifest.empty else 0; regs=int(manifest["registros"].sum()) if not manifest.empty else 0
                review=int(manifest["requieren_revision"].sum()) if not manifest.empty else 0; gap=int(manifest["brecha_historica"].sum()) if not manifest.empty else 0
                self._batch_completed=blocked==0 and processed>0; self._preflight_status="error" if blocked else "ok"
                self.result_state.setText("Resultados creados" if self._batch_completed else "Proceso con bloqueos"); self._set_pill(self.result_state,"ok" if self._batch_completed else "warn"); self.result_details.setText(f"{processed} archivo(s) procesados · {regs:,} registros · {review:,} para revisión. Se preservaron las columnas, la hoja original y una copia íntegra en fuentes_originales.")
                self._log(f"Lote: {processed} procesados, {blocked} bloqueados/error, {regs} registros. Manifest: {csv_path}")
                self._set_status("Normalización terminada" if not blocked else "Normalización con bloqueos","ok" if not blocked else "warn"); self._update_action_states()
                QMessageBox.information(self,"Proceso terminado",f"Procesados: {processed}\nBloqueados/error: {blocked}\nRegistros: {regs}\nBrecha histórica: {gap}\nRequieren revisión: {review}\n\nDatos originales preservados y verificados en fuentes_originales.\n{csv_path.name}")

            self._log("Normalizando lote… La tabla en pantalla NO se guarda automáticamente como receta.")
            self._start_task("Normalizando lote…",lambda: process_batch(files,out,territory,recipes=recipes,require_approved_recipe=require,ledger=ledger,policy=policy,rulepack=rulepack,resume=resume,workers=workers),done)
        except Exception as exc:
            self._error(exc)

    def _login(self):
        try:
            profile = self.profile.text().strip() or None
            username = self.username.text().strip() or None
            password = self.password.text() or None
            portal=self.portal.text().strip() or "https://www.arcgis.com"; save=self.save_profile.isChecked()

            def work():
                user=self.arc.connect(portal,username=username,password=password,profile=profile,save_profile=save)
                return user,self.arc.list_surveys()

            def done(result):
                user,surveys=result; self.survey_combo.clear(); self.survey_ids=[]
                for survey in surveys: self.survey_combo.addItem(f"{survey.title}  [{survey.item_id}]"); self.survey_ids.append(survey.item_id)
                self._arc_connected=True; self.login_status.setText(f"Conectado · {user} · {len(surveys)} surveys"); self._set_pill(self.login_status,"ok")
                self.metric_arcgis.set_value(str(len(surveys)),"surveys accesibles"); self.password.clear()
                self._log(f"ArcGIS: autenticado como {user}; {len(surveys)} surveys accesibles."); self._set_status("ArcGIS conectado","ok"); self._update_action_states()

            self.login_status.setText("Conectando…"); self._set_pill(self.login_status,"warn")
            self._start_task("Conectando con ArcGIS…",work,done)
        except Exception as exc:
            self._error(exc)

    def _gps_threshold(self) -> float | None:
        text = self.gps_accuracy.text().strip().replace(",", ".")
        if not text:
            return None
        value = float(text)
        if value <= 0:
            raise ValueError("El umbral GPS debe ser mayor que cero.")
        return value

    def _selected_survey_id(self) -> str:
        if self.survey_combo.currentIndex() < 0 or not self.survey_ids:
            raise ValueError("Autentiquese y seleccione un Survey fuente.")
        return self.survey_ids[self.survey_combo.currentIndex()]

    def _scan_portfolio(self):
        try:
            territory=self._territory(); base=Path(self.out_path.text() or Path.cwd())/"portfolio_survey123"
            target=self.capture_target.currentText(); manzana=self.online_manzana.isChecked(); use_js=not self.public_survey.isChecked(); gps=self._gps_threshold(); gps_block=self.gps_accuracy_block.isChecked()
            self._log("Inventariando Survey123 accesibles y ejecutando preflight read-only...")

            def done(result):
                csv_path,_json_path,frame=result; ready=int((frame["status"]=="READY").sum()) if not frame.empty else 0; blocked=int((frame["status"]=="BLOCKED").sum()) if not frame.empty else 0; errors=int((frame["status"]=="ERROR").sum()) if not frame.empty else 0
                self._log(f"Portfolio: READY={ready}, BLOCKED={blocked}, ERROR={errors} -> {csv_path}"); self._set_status("Portfolio inventariado","ok" if not errors else "warn")
                QMessageBox.information(self,"Portfolio Survey123",f"Listos: {ready}\nBloqueados: {blocked}\nErrores: {errors}\n\n{csv_path}")

            self._start_task("Inventariando portfolio…",lambda: scan_survey_portfolio(self.arc,territory,base,capture_target=target,manzana_aplica=manzana,use_js_projection=use_js,gps_accuracy_threshold=gps,gps_accuracy_block=gps_block),done)
        except Exception as exc:
            self._error(exc)

    def _preflight_online_copy(self):
        try:
            territory=self._territory(); sid=self._selected_survey_id(); manzana=self.online_manzana.isChecked(); use_js=not self.public_survey.isChecked(); gps=self._gps_threshold(); gps_block=self.gps_accuracy_block.isChecked(); target=self.capture_target.currentText()
            self._log(f"Prevalidando Survey {sid} sin crear items...")

            def done(pf):
                for warning in pf.warnings: self._log(f"PRECHECK: {warning}")
                if pf.patch_report.blockers: self._log("BLOQUEADORES: "+", ".join(pf.patch_report.blockers))
                self._set_status("Survey listo" if pf.ok else "Survey bloqueado","ok" if pf.ok else "error")
                QMessageBox.information(self,"Validación Survey123",("LISTO PARA PREPARAR" if pf.ok else "BLOQUEADO")+f"\nSurvey: {pf.source_title}\nBloqueadores: {len(pf.patch_report.blockers)}\nOpciones territoriales sin código: {len(pf.patch_report.unresolved_choices)}")

            self._start_task("Validando Survey…",lambda: self.arc.preflight_standardized_copy(sid,territory,manzana_aplica=manzana,use_js_projection=use_js,gps_accuracy_threshold=gps,gps_accuracy_block=gps_block,capture_target=target),done)
        except Exception as exc:
            self._error(exc)

    def _prepare_release_candidate(self):
        try:
            territory=self._territory(); sid=self._selected_survey_id(); base=Path(self.out_path.text() or Path.cwd())/"releases"
            manzana=self.online_manzana.isChecked(); use_js=not self.public_survey.isChecked(); gps=self._gps_threshold(); gps_block=self.gps_accuracy_block.isChecked(); target=self.capture_target.currentText(); prepared_by=getpass.getuser()
            self._log(f"Preparando Release Candidate de {sid}; no se crean items...")

            def done(rc):
                self.current_release_candidate=rc.directory; self._release_approved=False; self._log(f"Release Candidate {rc.release_id[:12]}: {rc.status} -> {rc.zip_path}")
                self._set_status("Candidato preparado","ok" if not rc.blockers else "warn"); self._update_action_states()
                QMessageBox.information(self,"Release Candidate",f"Estado: {rc.status}\nBloqueadores: {len(rc.blockers)}\n\n{rc.zip_path}")

            self._start_task("Preparando candidato…",lambda: self.arc.prepare_release_candidate(sid,territory,base,manzana_aplica=manzana,use_js_projection=use_js,gps_accuracy_threshold=gps,gps_accuracy_block=gps_block,capture_target=target,prepared_by=prepared_by),done)
        except Exception as exc:
            self._error(exc)

    def _approve_release_candidate(self):
        try:
            if self.current_release_candidate is None:
                folder = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta Release Candidate")
                if not folder: return
                self.current_release_candidate = Path(folder)
            approver, ok = QInputDialog.getText(self, "Aprobador", "Nombre del aprobador (debe ser distinto del preparador):")
            if not ok or not approver.strip(): return
            note, ok = QInputDialog.getMultiLineText(self, "Justificacion", "Justificacion de la aprobacion:")
            if not ok or not note.strip(): return
            path = approve_release_candidate(self.current_release_candidate, approver=approver.strip(), note=note.strip())
            self._release_approved=True; self._log(f"Release Candidate aprobado: {path}"); self._set_status("Candidato aprobado","ok"); self._update_action_states()
            QMessageBox.information(self, "Release aprobado", str(path))
        except Exception as exc:
            self._error(exc)

    def _publish_release_candidate(self):
        try:
            if self.current_release_candidate is None:
                folder = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta Release Candidate")
                if not folder: return
                self.current_release_candidate = Path(folder)
            candidate=self.current_release_candidate; title=self.new_title.text().strip() or None; folder=self.online_folder.text().strip() or None

            def done(receipt):
                self._log(f"Release publicado: {receipt.new_item_id} | recibo {receipt.receipt_path}"); self._set_status("Release publicado","ok")
                QMessageBox.information(self,"Release publicado",f"Item ID: {receipt.new_item_id}\n\n{receipt.receipt_path}")

            self._start_task("Publicando Release…",lambda: self.arc.publish_release_candidate(candidate,new_title=title,folder=folder),done)
        except Exception as exc:
            self._error(exc)

    def _log(self, text: str):
        self.log.append(text)

    def _error(self, exc: Exception):
        self._log(f"ERROR: {exc}")
        self._set_status(str(exc),"error")
        if hasattr(self,"login_status") and not self.survey_ids and self.login_status.text()=="Conectando…":
            self.login_status.setText("Sin conexión"); self._set_pill(self.login_status,"error")
        dialog=QMessageBox(self); dialog.setIcon(QMessageBox.Critical); dialog.setWindowTitle("No se pudo completar la operación")
        if isinstance(exc,FileNotFoundError):
            dialog.setText("No se encontró el archivo requerido."); dialog.setInformativeText(str(exc))
        elif isinstance(exc,ValueError):
            dialog.setText(str(exc)); dialog.setInformativeText("Revisa los datos indicados e inténtalo de nuevo.")
        else:
            dialog.setText("La operación no pudo completarse."); dialog.setInformativeText(str(exc))
        dialog.setDetailedText(repr(exc)); dialog.exec()

    def _update_ready_state(self):
        count = len(self.files)
        self.metric_files.set_value(str(count), f"encuesta{'s' if count != 1 else ''} cargada{'s' if count != 1 else ''}")
        self.header_context.setText(f"{count} encuesta{'s' if count != 1 else ''} preparada{'s' if count != 1 else ''}" if count else "Catálogo territorial integrado · listo para trabajar")
        self._update_action_states()

    @staticmethod
    def _set_pill(widget: QLabel, state: str):
        widget.setProperty("state", state)
        widget.style().unpolish(widget); widget.style().polish(widget)

    def closeEvent(self, event):
        if self._busy:
            QMessageBox.information(self,"Operación en curso","Espera a que termine la operación antes de cerrar la aplicación.")
            event.ignore(); return
        self.settings.setValue("output_dir", self.out_path.text())
        self.settings.setValue("portal", self.portal.text())
        self.settings.setValue("workers", self.workers.value())
        self.settings.setValue("window_geometry",self.saveGeometry())
        self.settings.setValue("last_page",self.pages.currentIndex())
        super().closeEvent(event)


def run_app():
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Survey GINF")
    app.setOrganizationName("SurveyGINF")
    app.setStyle("Fusion")
    available=set(QFontDatabase.families())
    for family in ("SF Pro Text", "SF Pro Display", "Segoe UI Variable Text", "Segoe UI", "Arial"):
        if family in available:
            app.setFont(QFont(family, 10)); break
    window = MainWindow(); window.show()
    return app.exec()
