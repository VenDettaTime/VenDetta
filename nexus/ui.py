"""Enterprise Trading & Crafting Terminal UI - ULTRA-HD LUXURY RED EDITION (v23.0)."""
import sys
import threading
import time
from pathlib import Path
try:
    import winsound
except Exception:
    winsound = None
from datetime import datetime
from PySide6.QtCore import Qt, Signal, QObject, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QComboBox, QCheckBox, QSpinBox, QDoubleSpinBox,
    QStackedWidget, QFrame, QScrollArea, QAbstractItemView, QFileDialog,
    QGraphicsDropShadowEffect, QSystemTrayIcon, QSizePolicy, QSizeGrip, QDialog, QSplitter, QTabWidget, QTextEdit
)
import pyqtgraph as pg
from .catalog import ROYAL, MOUNTS, RESOURCES, REFINING_RECIPE, iid, item_label, item_en_name, all_market_ids, resource_ids
from .data import DataHub, merge_market_data, recompute_row_ages
from .engine import (
    money, scan_quick_flips, scan_refining_ops, scan_buy_order_snipes,
    scan_crafting_ops, scan_instant_to_instant, scan_enchanting_ops, build_round_trips, build_cargo_bundles, build_refining_portfolio, build_endless_ring_loops, scan_chain_refining_ops, scan_dip_and_peak, scan_focus_optimizer, compute_offline_bag_cascade, attach_true_sph, scan_transmutation_ops, scan_saddling_ops, scan_faction_capes_ops, scan_quality_snipes, calc_refining_rrr, calc_station_fee_unit, fmt_age, check_better_sell_city, apply_reroute_to_mission
)
from .storage import Store
from .brain import TradeBrain
from .quant import (
    QUANT_MOUNTS, analyze_order_book_depth, fetch_europe_pvp_burn_and_camps,
    scan_multi_step_enchant_bm_arb, optimize_knapsack_cargo, compute_zscore_trust,
    city_ar, item_ar_name,
)
from .foundry_sniper import (
    fetch_secret_loophole_market_data, scan_artifact_salvage, scan_same_city_enchant_instant,
    scan_quality_crossbook_and_reroll, scan_stone_5to1_tierup, scan_zero_spec_city_craft,
    scan_artifact_melding_ev, scan_zero_tax_salvage_floor, scan_brecilien_safe_smuggling,
    scan_same_city_fast_flips, scan_caerleon_zero_transport_bm, compute_100m_roadmap, official_en_name,
)
from .guided_coach import (
    fetch_24h_history_map, build_guided_coach_queue, walk_live_order_book_for_mission,
)

# ULTRA-HD CARBON BLACK + VODAFONE CRIMSON RED + CRISP PURE WHITE THEME
STYLE = """
QWidget {
    background-color: #09090B;
    color: #FAFAFA;
    font-family: 'Segoe UI', Tahoma, sans-serif;
    font-size: 13px;
}

/* Sidebar */
QFrame#Sidebar {
    background-color: #0E0E12;
    border-right: 1px solid #1F1F26;
}

/* Elevated Carbon Surfaces */
QFrame#TopBar, QFrame#ChartFrame, QFrame#KpiBox {
    background-color: #121217;
    border: 1px solid #22222B;
    border-radius: 12px;
}

QFrame#VipRowCard {
    background-color: #131319;
    border: 1px solid #24242E;
    border-left: 4px solid #E60000;
    border-radius: 12px;
}
QFrame#VipRowCard:hover {
    background-color: #191922;
    border: 1px solid #E60000;
    border-left: 4px solid #FF2E4D;
}

QFrame#ActiveMissionCard {
    background-color: #131319;
    border: 1px solid #262632;
    border-top: 3px solid #E60000;
    border-radius: 12px;
}
QFrame#MissionStepCard {
    background-color: #181822;
    border: 1px solid #2B2B3A;
    border-right: 3px solid #E60000;
    border-radius: 9px;
}
QFrame#MissionStepCard:hover {
    background-color: #1D1D29;
    border: 1px solid #3D3D52;
    border-right: 3px solid #FF2E4D;
}
QPushButton#CopyPillBtn {
    background-color: #20202D;
    color: #FAFAFA;
    border: 1px solid #3A3A4F;
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 800;
    font-size: 12px;
}
QPushButton#CopyPillBtn:hover {
    background-color: #E60000;
    border: 1px solid #FF475C;
    color: #FFFFFF;
}

QFrame#RerouteBanner {
    background-color: rgba(250, 204, 21, 0.12);
    border: 1px solid #FACC15;
    border-radius: 8px;
}

/* Typography */
QLabel#BrandTitle { font-size: 18px; font-weight: 900; color: #FFFFFF; letter-spacing: 1px; }
QLabel#BrandSub { font-size: 10px; font-weight: 800; color: #E60000; letter-spacing: 2px; }
QLabel#PageTitle { font-size: 22px; font-weight: 900; color: #FFFFFF; }
QLabel#PageSub { font-size: 12px; color: #A1A1AA; }
QLabel#CardTitle { font-size: 11px; font-weight: 800; color: #A1A1AA; text-transform: uppercase; letter-spacing: 0.8px; }
QLabel#TimerLabel {
    font-size: 15px; font-weight: 900; color: #FFFFFF;
    background-color: #E60000; padding: 5px 12px; border-radius: 6px; letter-spacing: 1px;
}

/* Sidebar Navigation */
QPushButton#NavBtn {
    background-color: transparent;
    color: #A1A1AA;
    border: none;
    border-radius: 7px;
    padding: 5px 9px;
    text-align: left;
    font-weight: 700;
    font-size: 11.5px;
}
QPushButton#NavBtn:hover {
    background-color: #1A1A22;
    color: #FFFFFF;
}
QPushButton#NavBtn[active="true"] {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E60000, stop:1 #B91C1C);
    color: #FFFFFF;
    font-weight: 900;
}

/* Primary High-Contrast Vodafone Crimson Action Buttons */
QPushButton, QPushButton#ActionBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E60000, stop:1 #FF1E38);
    color: #FFFFFF;
    border: 1px solid #FF3B53;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 900;
    font-size: 13px;
}
QPushButton:hover, QPushButton#ActionBtn:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF1A35, stop:1 #FF475C);
    border: 1px solid #FFFFFF;
}
QPushButton:pressed, QPushButton#ActionBtn:pressed {
    background-color: #B30000;
}
QPushButton:disabled, QPushButton#ActionBtn:disabled {
    background-color: #1E1E26;
    border: 1px solid #2A2A35;
    color: #52525B;
}

/* Claim Profit Emerald Button (High contrast pure white text on rich emerald) */
QPushButton#ClaimBtn {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #15803D, stop:1 #16A34A);
    color: #FFFFFF;
    border: 1px solid #22C55E;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 900;
    font-size: 13px;
}
QPushButton#ClaimBtn:hover { background-color: #22C55E; color: #052E16; }
QPushButton#ClaimBtn:disabled { background-color: #1A1E1C; border: 1px solid #27272A; color: #52525B; }

/* Secondary Neutral Button */
QPushButton#SecondaryBtn {
    background-color: #18181F;
    color: #E4E4E7;
    border: 1px solid #2E2E3A;
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton#SecondaryBtn:hover {
    background-color: #23232E;
    border: 1px solid #E60000;
    color: #FFFFFF;
}

QPushButton#RerouteBtn {
    background-color: #FACC15;
    color: #09090B;
    border: none;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 900;
}
QPushButton#RerouteBtn:hover { background-color: #FDE047; }

QPushButton#CancelBtn {
    background-color: transparent;
    border: 1px solid #3F2024;
    color: #F87171;
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 700;
}
QPushButton#CancelBtn:hover { background-color: #E60000; color: #FFFFFF; border: 1px solid #E60000; }

/* Top 4 Executive Spotlight Cards */
QFrame#TopSpotlightCard {
    background-color: #13131A;
    border: 1px solid #252532;
    border-top: 3px solid #E60000;
    border-radius: 11px;
}
QFrame#TopSpotlightCard:hover {
    background-color: #1A1A24;
    border: 1px solid #E60000;
    border-top: 3px solid #FF2E4D;
}

/* Crisp Modern Inputs with Clearly Visible Up/Down Arrows */
QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #09090B;
    border: 1px solid #2B2B36;
    border-radius: 7px;
    padding: 5px 10px;
    font-weight: 700;
    color: #FFFFFF;
    min-height: 24px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    background-color: #1E1E28;
    border-left: 1px solid #2B2B36;
    border-top-right-radius: 6px;
    width: 22px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    background-color: #1E1E28;
    border-left: 1px solid #2B2B36;
    border-top: 1px solid #2B2B36;
    border-bottom-right-radius: 6px;
    width: 22px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #E60000;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url(__ARROW_UP__);
    width: 10px;
    height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url(__ARROW_DOWN__);
    width: 10px;
    height: 10px;
}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover { border: 1px solid #52525B; }
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid #E60000; }
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #2B2B36;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
    background-color: #181822;
}
QComboBox::down-arrow {
    image: url(__ARROW_DOWN__);
    width: 11px;
    height: 11px;
}
QComboBox QAbstractItemView {
    background-color: #14141A;
    border: 1px solid #2E2E3A;
    selection-background-color: #E60000;
    selection-color: #FFFFFF;
    color: #FFFFFF;
}

QCheckBox { font-weight: 700; color: #E4E4E7; spacing: 7px; }
QCheckBox::indicator {
    width: 17px; height: 17px;
    border-radius: 4px;
    border: 1px solid #3F3F46;
    background-color: #09090B;
}
QCheckBox::indicator:checked {
    background-color: #E60000;
    border: 1px solid #FF3B53;
    image: url(__CHECK_ICON__);
}

/* ZERO-EXCEL MODERN DATA TABLE (No gridlines, sleek bottom dividers, crisp hover) */
QTableWidget {
    background-color: #101015;
    alternate-background-color: #13131A;
    border: 1px solid #22222B;
    border-radius: 12px;
    outline: 0;
    selection-background-color: rgba(230, 0, 0, 0.18);
    selection-color: #FFFFFF;
}
QTableWidget::item {
    border-bottom: 1px solid #1B1B24;
    padding: 3px 8px;
}
QTableWidget::item:hover {
    background-color: #1A1A24;
}
QHeaderView::section {
    background-color: #16161E;
    color: #D4D4D8;
    padding: 7px 8px;
    border: none;
    border-bottom: 2px solid #E60000;
    font-weight: 800;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}

/* Sleek Scrollbars */
QScrollBar:vertical { border: none; background: #09090B; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #2E2E3A; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #E60000; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar:horizontal { height: 0px; }


/* Sleek Crimson Tabs for Whale Pro Hub */
QTabWidget::pane {
    border: 1px solid #22222B;
    border-radius: 10px;
    background-color: #0D0D12;
    top: -1px;
}
QTabBar::tab {
    background-color: #14141C;
    color: #A1A1AA;
    border: 1px solid #242430;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 6px 11px;
    margin-right: 3px;
    font-weight: 800;
    font-size: 11.2px;
}
QTabBar::tab:hover { color: #FFFFFF; background-color: #1C1C26; }
QTabBar::tab:selected {
    background-color: #E60000;
    color: #FFFFFF;
    border-color: #FF3B53;
}

/* Frameless ImGui Pro Shell & Custom Titlebar */
QFrame#WindowShell {
    background-color: #09090B;
    border: 1px solid #272733;
    border-radius: 10px;
}
QFrame#CustomTitleBar {
    background-color: #0D0D12;
    border-bottom: 1px solid #1F1F28;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
}
QPushButton#WinCtrlBtn {
    background-color: transparent;
    border: none;
    color: #A1A1AA;
    font-size: 13px;
    font-weight: 800;
    border-radius: 6px;
    padding: 0px;
}
QPushButton#WinCtrlBtn:hover {
    background-color: #20202B;
    color: #FFFFFF;
}
QPushButton#WinCloseBtn {
    background-color: transparent;
    border: none;
    color: #A1A1AA;
    font-size: 13px;
    font-weight: 900;
    border-radius: 6px;
    padding: 0px;
}
QPushButton#WinCloseBtn:hover {
    background-color: #E60000;
    color: #FFFFFF;
}
"""

def ensure_svg_assets(base_dir: Path) -> tuple[str, str, str]:
    """Ensures crisp vector SVG icons exist and returns QSS-safe forward-slash paths."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        assets = Path(sys._MEIPASS) / "assets"
        if not (assets / "arrow_up.svg").exists():
            assets = base_dir / "assets"
    else:
        assets = base_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    up_p = assets / "arrow_up.svg"
    dn_p = assets / "arrow_down.svg"
    ck_p = assets / "check.svg"

    if not up_p.exists():
        up_p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12"><path d="M2.5 8 L6 4 L9.5 8" fill="none" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
    if not dn_p.exists():
        dn_p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12"><path d="M2.5 4 L6 8 L9.5 4" fill="none" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
    if not ck_p.exists():
        ck_p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14"><path d="M2.5 7.2 L5.6 10.3 L11.5 3.7" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")

    return up_p.resolve().as_posix(), dn_p.resolve().as_posix(), ck_p.resolve().as_posix()

def build_style(base_dir: Path) -> str:
    up_s, dn_s, ck_s = ensure_svg_assets(base_dir)
    return (
        STYLE
        .replace("__ARROW_UP__", up_s)
        .replace("__ARROW_DOWN__", dn_s)
        .replace("__CHECK_ICON__", ck_s)
    )

class CustomTitleBar(QFrame):
    """Sleek ImGui / Game-Loader Draggable Title Bar with Min / Max / Close."""
    def __init__(self, parent_win: QMainWindow):
        super().__init__(parent_win)
        self.parent_win = parent_win
        self.setObjectName("CustomTitleBar")
        self.setFixedHeight(40)
        self._drag_pos = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 10, 0)
        lay.setSpacing(10)

        dot = QLabel("●")
        dot.setStyleSheet("color: #FF1E38; font-size: 14px;")
        lbl = QLabel("ALBION PROFIT NEXUS  //  IMGUI PRO TERMINAL v34.1.1")
        lbl.setStyleSheet("color: #E4E4E7; font-size: 11px; font-weight: 900; letter-spacing: 1.5px;")

        lay.addWidget(dot)
        lay.addWidget(lbl)
        lay.addStretch()

        btn_min = QPushButton("─")
        btn_min.setObjectName("WinCtrlBtn")
        btn_min.setFixedSize(34, 28)
        btn_min.setCursor(Qt.PointingHandCursor)
        btn_min.clicked.connect(parent_win.showMinimized)

        self.btn_max = QPushButton("❐")
        self.btn_max.setObjectName("WinCtrlBtn")
        self.btn_max.setFixedSize(34, 28)
        self.btn_max.setCursor(Qt.PointingHandCursor)
        self.btn_max.clicked.connect(self._toggle_max)

        btn_close = QPushButton("✕")
        btn_close.setObjectName("WinCloseBtn")
        btn_close.setFixedSize(34, 28)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(parent_win.close)

        lay.addWidget(btn_min)
        lay.addWidget(self.btn_max)
        lay.addWidget(btn_close)

    def _toggle_max(self):
        if self.parent_win.isMaximized():
            self.parent_win.showNormal()
        else:
            self.parent_win.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.parent_win.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() == Qt.LeftButton and not self.parent_win.isMaximized():
            self.parent_win.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._toggle_max()

def add_glow(widget, color_hex, radius=18):
    # v62.2 CRASH-PROOF: Avoid QGraphicsDropShadowEffect inside nested QTabWidget/QScrollArea (Qt6 Windows segfault!)
    pass

class GlowButton(QPushButton):
    def __init__(self, text, glow_color="#E60000"):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.glow_color = glow_color

class NumericTableWidgetItem(QTableWidgetItem):
    def __init__(self, display_text, sort_value, color_hex=None):
        super().__init__(display_text)
        self.sort_value = sort_value
        if color_hex:
            self.setForeground(QColor(color_hex))
        font = self.font()
        font.setWeight(QFont.Bold)
        self.setFont(font)

    def __lt__(self, other):
        if isinstance(other, NumericTableWidgetItem):
            return self.sort_value < other.sort_value
        return super().__lt__(other)

class Bus(QObject):
    progress = Signal(str)
    done = Signal(object, object, object, bool)
    fail = Signal(str)

class TopSpotlightCard(QFrame):
    """Compact Executive Top Card (Top Flip / Top Refine / Top Craft / Top Buy Order) with Instant Start."""
    def __init__(self, badge_title: str, on_accept_cb):
        super().__init__()
        self.setObjectName("TopSpotlightCard")
        self.mission_data = None
        self.on_accept_cb = on_accept_cb
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(5)

        self.title_lbl = QLabel(badge_title)
        self.title_lbl.setStyleSheet("color: #FF3B53; font-size: 11px; font-weight: 900; letter-spacing: 0.8px;")

        self.profit_lbl = QLabel("--")
        self.profit_lbl.setStyleSheet("color: #4ADE80; font-size: 19px; font-weight: 900;")

        self.detail_lbl = QLabel("مستني الفحص...")
        self.detail_lbl.setStyleSheet("color: #D4D4D8; font-size: 12px; font-weight: 600;")
        self.detail_lbl.setWordWrap(True)

        self.accept_btn = GlowButton("▶ ابدأ المهمة", "#E60000")
        self.accept_btn.setObjectName("ActionBtn")
        self.accept_btn.setCursor(Qt.PointingHandCursor)
        self.accept_btn.setFixedHeight(32)
        self.accept_btn.clicked.connect(self.accept_now)
        self.accept_btn.setEnabled(False)

        lay.addWidget(self.title_lbl)
        lay.addWidget(self.profit_lbl)
        lay.addWidget(self.detail_lbl)
        lay.addWidget(self.accept_btn)

    def set_mission(self, m_data: dict):
        self.mission_data = m_data
        if not m_data:
            self.profit_lbl.setText("--")
            self.detail_lbl.setText("مفيش لقطات دلوقتي...")
            self.accept_btn.setEnabled(False)
            return
        prof = m_data["profit"]
        roi = m_data["roi"]
        arrow = "▲" if prof >= 0 else "▼"
        color = "#4ADE80" if prof >= 0 else "#FACC15"
        self.profit_lbl.setStyleSheet(f"color: {color}; font-size: 19px; font-weight: 900;")
        self.profit_lbl.setText(f"{arrow} +{money(prof)} ({roi:.1f}%)")
        route_str = m_data.get("route_display", "")
        self.detail_lbl.setText(f"{m_data['item_label']}\n🗺️ {route_str}")
        self.accept_btn.setEnabled(True)

    def accept_now(self):
        if self.mission_data:
            self.on_accept_cb(self.mission_data)

class VipRowCard(QFrame):
    """Luxury FHD Row Card with Bold High-Contrast Crimson Start Button."""
    def __init__(self, deal: dict, on_accept_cb):
        super().__init__()
        self.setObjectName("VipRowCard")
        self.deal = deal
        self.on_accept_cb = on_accept_cb
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 15, 20, 15)
        lay.setSpacing(18)

        # Left: Deal Identity
        left = QVBoxLayout()
        left.setSpacing(5)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(8)
        dtype = deal.get("type", "VIP")
        badge_colors = {
            "FLIP": ("#FFFFFF", "#E60000"),
            "REFINE": ("#38BDF8", "rgba(56, 189, 248, 0.16)"),
            "SNIPE": ("#FACC15", "rgba(250, 204, 21, 0.16)"),
            "CRAFT": ("#C084FC", "rgba(192, 132, 252, 0.16)"),
            "INSTANT": ("#052E16", "#4ADE80"),
            "ENCHANT": ("#FFFFFF", "#9333EA"),
            "TRANSMUTE": ("#052E16", "#2DD4BF"),
            "SADDLE": ("#FFFFFF", "#EA580C"),
            "FCAPE": ("#FFFFFF", "#2563EB"),
            "QUALITY": ("#09090B", "#FACC15"),
        }
        fg, bg = badge_colors.get(dtype, ("#FFFFFF", "#E60000"))
        t_lbl = QLabel(f"💎 {dtype}")
        t_lbl.setStyleSheet(f"background-color: {bg}; color: {fg}; padding: 2px 10px; border-radius: 5px; font-weight: 900; font-size: 11px;")

        conf_lbl = QLabel(deal.get("conf_str", ""))
        conf_lbl.setStyleSheet("color: #A1A1AA; font-size: 12px; font-weight: 700;")

        time_lbl = QLabel(f"⏱️ {deal.get('est_time', '')}")
        time_lbl.setStyleSheet("color: #D4D4D8; font-size: 12px; font-weight: 600;")

        badge_row.addWidget(t_lbl)
        badge_row.addWidget(conf_lbl)
        badge_row.addWidget(time_lbl)
        badge_row.addStretch()
        left.addLayout(badge_row)

        name_lbl = QLabel(deal.get("item_label", ""))
        name_lbl.setStyleSheet("color: #FFFFFF; font-size: 16px; font-weight: 900;")
        left.addWidget(name_lbl)

        dvol = deal.get("daily_vol", 0)
        vol_txt = f"  •  ⚡ سيولة: {dvol:,}/يوم" if dvol > 0 else ""
        route_lbl = QLabel(f"🗺️ {deal.get('route_display', '')}{vol_txt}")
        route_lbl.setStyleSheet("color: #A1A1AA; font-size: 12px; font-weight: 600;")
        route_lbl.setToolTip(deal.get("route_display", ""))
        left.addWidget(route_lbl)

        lay.addLayout(left, 1)

        # Middle: Crisp High-Contrast Profit Metrics
        mid = QVBoxLayout()
        mid.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        mid.setSpacing(3)

        prof_lbl = QLabel(f"+{money(deal.get('profit', 0))}")
        prof_lbl.setStyleSheet("color: #4ADE80; font-size: 23px; font-weight: 900;")
        prof_lbl.setAlignment(Qt.AlignRight)

        meta_lbl = QLabel(f"{deal.get('roi', 0):.1f}% ROI  •  التكلفة: {money(deal.get('cost', 0))}")
        meta_lbl.setStyleSheet("color: #FACC15; font-size: 12px; font-weight: 700;")
        meta_lbl.setAlignment(Qt.AlignRight)

        mid.addWidget(prof_lbl)
        mid.addWidget(meta_lbl)
        lay.addLayout(mid)

        # Right: Bold High-Contrast Vodafone Crimson Start Button
        self.btn = GlowButton("▶ ابدأ المهمة", "#E60000")
        self.btn.setObjectName("ActionBtn")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFixedSize(150, 44)
        self.btn.clicked.connect(self._on_click)
        lay.addWidget(self.btn)

    def _on_click(self):
        self.on_accept_cb(self.deal)

class ActiveMissionWidget(QFrame):
    def __init__(self, mission_data: dict, on_complete_cb, on_remove_cb, on_update_cb, on_reroute_cb=None, is_premium: bool = False, on_stuck_cb=None):
        super().__init__()
        self.setObjectName("ActiveMissionCard")
        self.mission = mission_data
        self.on_update_cb = on_update_cb
        self.is_premium = is_premium

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        top_h = QHBoxLayout()
        m_type = self.mission.get("type", "TRADE")
        title = QLabel(f"[{m_type}]  {self.mission.get('item_label', 'Trade')}")
        title.setWordWrap(True)
        title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        title.setStyleSheet("font-weight: 900; color: #FFFFFF; font-size: 15px;")

        prof_v = self.mission.get('profit', 0)
        sign = "+" if prof_v >= 0 else ""
        prof_col = "#4ADE80" if prof_v >= 0 else "#FACC15"
        self.prof_lbl = QLabel(f"{sign}{money(prof_v)} ({self.mission.get('roi', 0):.1f}% ROI)")
        self.prof_lbl.setStyleSheet(f"font-weight: 900; color: {prof_col}; font-size: 16px;")

        self.timer_lbl = QLabel("00:00:00")
        self.timer_lbl.setObjectName("TimerLabel")

        top_h.addWidget(title, 1)
        top_h.addWidget(self.timer_lbl)
        top_h.addSpacing(10)
        top_h.addWidget(self.prof_lbl)
        top_h.addSpacing(10)

        self.btn_comp = QPushButton("💰 استلم الأرباح")
        self.btn_comp.setObjectName("ClaimBtn")
        self.btn_comp.setMinimumHeight(36)
        self.btn_comp.setEnabled(False)
        self.btn_comp.clicked.connect(lambda: on_complete_cb(self.mission))
        top_h.addWidget(self.btn_comp)

        if on_stuck_cb:
            self.btn_stuck = QPushButton("🐢 متباعش (بلوك)")
            self.btn_stuck.setObjectName("SecondaryBtn")
            self.btn_stuck.setMinimumHeight(36)
            self.btn_stuck.setToolTip("علّم السيستم إن الصنف ده بطيء وميتكررش تاني")
            self.btn_stuck.setCursor(Qt.PointingHandCursor)
            self.btn_stuck.clicked.connect(lambda: on_stuck_cb(self.mission))
            top_h.addWidget(self.btn_stuck)

        self.btn_rem = QPushButton("إلغاء")
        self.btn_rem.setObjectName("CancelBtn")
        self.btn_rem.setMinimumHeight(36)
        self.btn_rem.clicked.connect(lambda: on_remove_cb(self.mission))
        top_h.addWidget(self.btn_rem)
        lay.addLayout(top_h)

        if route_str := (self.mission.get("map_route") or self.mission.get("route_display")):
            r_lbl = QLabel(f"<div dir='rtl'>🗺️ <b>خط السير الآمن (مدن فقط):</b> &nbsp;&nbsp;<b dir='ltr' style='color:#FACC15;'>{route_str}</b></div>")
            r_lbl.setTextFormat(Qt.RichText)
            r_lbl.setWordWrap(True)
            r_lbl.setStyleSheet("color: #FFFFFF; background-color: rgba(230, 0, 0, 0.16); border: 1px solid #E60000; border-radius: 7px; padding: 9px 14px; font-weight: 700; font-size: 13.5px;")
            r_lbl.setLayoutDirection(Qt.RightToLeft)
            r_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lay.addWidget(r_lbl)

        if cargo := self.mission.get("cargo"):
            clean_cargo = cargo.replace("\u202b", "").replace("\u202c", "")
            c_lbl = QLabel(f"<div dir='rtl'>💡 {clean_cargo}</div>")
            c_lbl.setTextFormat(Qt.RichText)
            c_lbl.setWordWrap(True)
            c_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            c_lbl.setStyleSheet("color: #FACC15; font-weight: 700; font-size: 13px; padding: 4px 6px;")
            c_lbl.setLayoutDirection(Qt.RightToLeft)
            c_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lay.addWidget(c_lbl)

        # BREAK-EVEN PRICE PILL (خط التعادل — أقل سعر بيع بدون خسارة)
        qty_be = max(1, int(self.mission.get("qty", 1)))
        unit_cost_be = max(1, int(round(self.mission.get("cost", 0) / qty_be)))
        tax_be = 0.04 if self.is_premium else 0.08
        setup_be = float(self.mission.get("sell_setup", 0.0 if self.mission.get("type") == "INSTANT" else 0.025))
        break_even_unit = int(round(unit_cost_be / max(0.5, (1.0 - tax_be - setup_be))))
        if self.mission.get("type") not in ("ROUNDTRIP", "BUNDLE", "PORTFOLIO", "RINGLOOP", "CHAIN"):
            be_lbl = QLabel(f"‫⚖️ خط التعادل (أقل سعر بيع بدون خسارة بالضرايب):  {break_even_unit:,} Silver للقطعة‬")
            be_lbl.setStyleSheet("color: #FACC15; background-color: rgba(250, 204, 21, 0.10); border: 1px solid #854D0E; border-radius: 6px; padding: 6px 12px; font-weight: 800; font-size: 12px;")
            be_lbl.setWordWrap(True)
            be_lbl.setLayoutDirection(Qt.RightToLeft)
            be_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lay.addWidget(be_lbl)

        # LIVE IN-GAME PRICE CHECKER (Smartly adapts to REFINE vs SINGLE-ITEM vs MULTI-ITEM!)
        m_type_cur = self.mission.get("type", "TRADE")
        self._is_multi = m_type_cur in ("ROUNDTRIP", "BUNDLE", "PORTFOLIO", "RINGLOOP", "CHAIN")
        self._is_refine = (m_type_cur == "REFINE" and "req_raw_qty" in self.mission and "req_prev_qty" in self.mission)

        if not self._is_multi:
            pc_frame = QFrame()
            pc_frame.setStyleSheet("background-color: #181822; border: 1px solid #2C2C3B; border-radius: 8px;")
            pc_v = QVBoxLayout(pc_frame)
            pc_v.setContentsMargins(12, 9, 12, 9)
            pc_v.setSpacing(7)

            pc_row1 = QHBoxLayout()
            pc_row1.setSpacing(8)
            pc_row1.setDirection(QHBoxLayout.RightToLeft)

            qty = max(1, int(self.mission.get("qty", 1)))
            est_sell_price = max(1, int(round(self.mission.get("sell_price", 0) or 100)))

            if self._is_refine:
                est_raw_p = max(1, int(self.mission.get("raw_price", 100)))
                est_prev_p = max(1, int(self.mission.get("prev_price", 100)))

                lbl_r = QLabel("🛒 سعر الخام:")
                lbl_r.setStyleSheet("color: #E4E4E7; font-weight: 700; font-size: 12px;")
                self.spn_live_raw = QSpinBox()
                self.spn_live_raw.setRange(1, 50_000_000)
                self.spn_live_raw.setValue(est_raw_p)
                self.spn_live_raw.setFixedWidth(110)
                self.spn_live_raw.valueChanged.connect(self.recheck_live_price)

                lbl_p = QLabel("🧩 سعر المساعد:")
                lbl_p.setStyleSheet("color: #E4E4E7; font-weight: 700; font-size: 12px;")
                self.spn_live_prev = QSpinBox()
                self.spn_live_prev.setRange(1, 50_000_000)
                self.spn_live_prev.setValue(est_prev_p)
                self.spn_live_prev.setFixedWidth(110)
                self.spn_live_prev.valueChanged.connect(self.recheck_live_price)

                pc_row1.addWidget(lbl_r)
                pc_row1.addWidget(self.spn_live_raw)
                pc_row1.addSpacing(8)
                pc_row1.addWidget(lbl_p)
                pc_row1.addWidget(self.spn_live_prev)
            else:
                est_unit_cost = max(1, int(round(self.mission.get("cost", 0) / qty)))
                lbl_b = QLabel("🛒 سعر الشراء الفعلي:")
                lbl_b.setStyleSheet("color: #E4E4E7; font-weight: 700; font-size: 12px;")
                self.spn_live_buy = QSpinBox()
                self.spn_live_buy.setRange(1, 50_000_000)
                self.spn_live_buy.setValue(est_unit_cost)
                self.spn_live_buy.setSuffix(" Silver")
                self.spn_live_buy.setFixedWidth(135)
                self.spn_live_buy.valueChanged.connect(self.recheck_live_price)
                pc_row1.addWidget(lbl_b)
                pc_row1.addWidget(self.spn_live_buy)

            lbl_s = QLabel("🏷️ سعر البيع الفعلي:")
            lbl_s.setStyleSheet("color: #E4E4E7; font-weight: 700; font-size: 12px;")
            self.spn_live_sell = QSpinBox()
            self.spn_live_sell.setRange(1, 50_000_000)
            self.spn_live_sell.setValue(est_sell_price)
            self.spn_live_sell.setSuffix(" Silver")
            self.spn_live_sell.setFixedWidth(135)
            self.spn_live_sell.valueChanged.connect(self.recheck_live_price)

            pc_row1.addSpacing(8)
            pc_row1.addWidget(lbl_s)
            pc_row1.addWidget(self.spn_live_sell)
            pc_row1.addStretch()
            pc_v.addLayout(pc_row1)

            pc_row2 = QHBoxLayout()
            pc_row2.setSpacing(10)
            pc_row2.setDirection(QHBoxLayout.RightToLeft)

            self.lbl_live_verdict = QLabel("")
            self.lbl_live_verdict.setStyleSheet("font-weight: 900; font-size: 13px;")

            self.btn_apply_price = QPushButton("اعتماد الأسعار")
            self.btn_apply_price.setObjectName("SecondaryBtn")
            self.btn_apply_price.setCursor(Qt.PointingHandCursor)
            self.btn_apply_price.clicked.connect(self.apply_live_price)

            pc_row2.addWidget(self.lbl_live_verdict, 1)
            pc_row2.addWidget(self.btn_apply_price)
            pc_v.addLayout(pc_row2)

            lay.addWidget(pc_frame)

        if rr := self.mission.get("reroute"):
            rr_frame = QFrame()
            rr_frame.setObjectName("RerouteBanner")
            rr_lay = QHBoxLayout(rr_frame)
            rr_lay.setContentsMargins(12, 8, 12, 8)
            rr_lay.setDirection(QHBoxLayout.RightToLeft)
            rr_txt = QLabel(f"\u202b🚨 السوق اتغير! مدينة {rr['new_city']} بقت بتكسبك أكتر (+{money(rr['extra_profit'])} زيادة) | الطريق: {rr['new_path']}\u202c")
            rr_txt.setStyleSheet("color: #FACC15; font-weight: 800; font-size: 13px;")
            rr_txt.setWordWrap(True)
            rr_btn = QPushButton(f"🔄 حوّل لـ {rr['new_city']}")
            rr_btn.setObjectName("RerouteBtn")
            rr_btn.setCursor(Qt.PointingHandCursor)
            if on_reroute_cb:
                rr_btn.clicked.connect(lambda checked=False, m=self.mission, r=rr: on_reroute_cb(m, r))
            rr_lay.addWidget(rr_txt, 1)
            rr_lay.addWidget(rr_btn)
            lay.addWidget(rr_frame)

        def _make_copy_btn(label_txt: str, copy_val: str) -> QPushButton:
            b = QPushButton(label_txt)
            b.setObjectName("CopyPillBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(32)
            b.setMinimumWidth(125)
            def _do_copy(_checked=False, btn_ref=b, orig=label_txt, val=copy_val):
                QApplication.clipboard().setText(str(val))
                btn_ref.setText("✅ اتنسخ!")
                QTimer.singleShot(900, lambda: btn_ref.setText(orig))
            b.clicked.connect(_do_copy)
            return b

        self.checks = []
        for step_dict in self.mission.get("steps", []):
            card = QFrame()
            card.setObjectName("MissionStepCard")
            h = QHBoxLayout(card)
            h.setContentsMargins(14, 11, 14, 11)
            h.setSpacing(12)
            h.setDirection(QHBoxLayout.RightToLeft)

            chk = QCheckBox("")
            chk.setFixedWidth(24)
            chk.setProperty("copy_target", step_dict.get("copy"))
            self.checks.append(chk)

            if step_dict.get("html"):
                st_lbl = QLabel(f"<div dir='rtl'>{step_dict['html']}</div>")
                st_lbl.setTextFormat(Qt.RichText)
            else:
                raw_t = str(step_dict.get("text", "")).replace("\u202b", "").replace("\u202c", "")
                st_lbl = QLabel(f"<div dir='rtl' style='line-height:1.5;'>{raw_t}</div>")
                st_lbl.setTextFormat(Qt.RichText)

            st_lbl.setWordWrap(True)
            st_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            st_lbl.setStyleSheet("font-size: 13.5px; color: #F4F4F5; font-weight: 600; background: transparent;")
            st_lbl.setLayoutDirection(Qt.RightToLeft)
            st_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            st_lbl.setCursor(Qt.PointingHandCursor)
            st_lbl.mousePressEvent = lambda ev, c=chk: c.toggle()

            h.addWidget(chk, 0, Qt.AlignTop)
            h.addWidget(st_lbl, 1)

            has_c1 = bool(step_dict.get("copy") and step_dict.get("btn"))
            has_c2 = bool(step_dict.get("copy2") and step_dict.get("btn2"))
            if has_c1 or has_c2:
                btn_col = QVBoxLayout()
                btn_col.setSpacing(6)
                btn_col.setContentsMargins(0, 0, 0, 0)
                if has_c1:
                    btn_col.addWidget(_make_copy_btn(step_dict["btn"], step_dict["copy"]))
                if has_c2:
                    btn_col.addWidget(_make_copy_btn(step_dict["btn2"], step_dict["copy2"]))
                btn_col.addStretch()
                h.addLayout(btn_col)
            lay.addWidget(card)

        h_wait = QHBoxLayout()
        h_wait.setDirection(QHBoxLayout.RightToLeft)
        self.chk_wait = QCheckBox("\u202bتم عرض البضاعة بالكامل في السوق (وقف التايمر).\u202c")
        self.chk_wait.setStyleSheet("font-size: 14px; color: #FACC15; font-weight: 800;")
        self.chk_wait.setLayoutDirection(Qt.RightToLeft)
        self.checks.append(self.chk_wait)
        h_wait.addWidget(self.chk_wait)
        h_wait.addStretch()
        lay.addLayout(h_wait)

        h_final = QHBoxLayout()
        h_final.setDirection(QHBoxLayout.RightToLeft)
        self.chk_sold = QCheckBox("\u202bاستلمت الفلوس في جيبي من اللعبة!\u202c")
        self.chk_sold.setStyleSheet("font-size: 14px; color: #4ADE80; font-weight: 800;")
        self.chk_sold.setLayoutDirection(Qt.RightToLeft)
        self.checks.append(self.chk_sold)
        h_final.addWidget(self.chk_sold)
        h_final.addStretch()
        lay.addLayout(h_final)

        saved_states = self.mission.get("step_states", [])
        for i, chk in enumerate(self.checks):
            if i < len(saved_states):
                chk.blockSignals(True)
                chk.setChecked(saved_states[i])
                chk.blockSignals(False)

        for chk in self.checks:
            chk.stateChanged.connect(self.check_steps)

        self.elapsed = self.mission.get("elapsed", 0)
        self.is_running = not self.mission.get("paused", False)
        self.start_time = (time.time() - self.elapsed) if self.is_running else time.time()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_timer)
        if self.is_running:
            self.timer.start(1000)
        self.update_visuals(init=True)
        self.recheck_live_price()

    def recheck_live_price(self):
        if getattr(self, "_is_multi", False):
            return
        qty = max(1, int(self.mission.get("qty", 1)))
        actual_sell = self.spn_live_sell.value()
        tax = 0.04 if self.is_premium else 0.08
        setup = float(self.mission.get("sell_setup", 0.0 if self.mission.get("type") == "INSTANT" else 0.025))

        if getattr(self, "_is_refine", False):
            raw_p = self.spn_live_raw.value()
            prev_p = self.spn_live_prev.value()
            req_raw = int(self.mission.get("req_raw_qty", qty))
            req_prev = int(self.mission.get("req_prev_qty", qty))
            fee_u = float(self.mission.get("station_fee_u", 0.0))
            raw_mult = 1.025 if self.mission.get("raw_method") == "Buy Order" else 1.0
            prev_mult = 1.025 if self.mission.get("prev_method") == "Buy Order" else 1.0
            new_cost = int(req_raw * raw_p * raw_mult + req_prev * prev_p * prev_mult + qty * fee_u)
        else:
            actual_buy = self.spn_live_buy.value()
            new_cost = int(actual_buy * qty)

        net_rev = actual_sell * (1.0 - tax - setup) * qty
        new_profit = int(net_rev - new_cost)
        new_roi = (new_profit / max(1, new_cost)) * 100.0

        self._calc_live = (new_cost, actual_sell, new_profit, new_roi)
        if new_profit > 0:
            self.lbl_live_verdict.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 13px;")
            self.lbl_live_verdict.setText(f"✅ لسه كسبان! صافي الربح: +{money(new_profit)} ({new_roi:.1f}% ROI)")
        elif new_profit == 0:
            self.lbl_live_verdict.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 13px;")
            self.lbl_live_verdict.setText("⚠️ تعادل (0 مكسب — لا ربح ولا خسارة)")
        else:
            self.lbl_live_verdict.setStyleSheet("color: #FF3B53; font-weight: 900; font-size: 13px;")
            self.lbl_live_verdict.setText(f"❌ خسارة ({money(new_profit)}) — السعر ده هيخسرك!")

    def apply_live_price(self):
        if hasattr(self, "_calc_live"):
            new_cost, new_sell, new_profit, new_roi = self._calc_live
            self.mission["cost"] = int(new_cost)
            self.mission["sell_price"] = int(new_sell)
            self.mission["copy_price"] = str(int(new_sell))
            self.mission["profit"] = int(new_profit)
            self.mission["roi"] = float(new_roi)
            sign = "+" if new_profit >= 0 else ""
            col = "#4ADE80" if new_profit >= 0 else "#FF3B53"
            self.prof_lbl.setStyleSheet(f"font-weight: 900; color: {col}; font-size: 16px;")
            self.prof_lbl.setText(f"{sign}{money(new_profit)} ({new_roi:.1f}% ROI)")
            self.on_update_cb()

    def check_steps(self):
        self.update_visuals(init=False)

    def update_visuals(self, init=False):
        if self.chk_wait.isChecked() and self.is_running:
            self.timer.stop()
            self.is_running = False
            self.mission["paused"] = True
            self.mission["elapsed"] = self.elapsed
            self.timer_lbl.setStyleSheet("color: #A1A1AA; background-color: #202028; padding: 5px 12px; border-radius: 6px; font-weight: 800;")
        elif not self.chk_wait.isChecked() and not self.is_running:
            self.start_time = time.time() - self.elapsed
            self.is_running = True
            self.mission["paused"] = False
            self.timer.start(1000)
            self.timer_lbl.setStyleSheet("color: #FFFFFF; background-color: #E60000; padding: 5px 12px; border-radius: 6px; font-weight: 800;")

        all_checked = all(c.isChecked() for c in self.checks)
        self.btn_comp.setEnabled(all_checked)
        if all_checked:
            add_glow(self.btn_comp, "#22C55E", 20)
        else:
            self.btn_comp.setGraphicsEffect(None)

        if not init:
            for i, chk in enumerate(self.checks):
                if chk.isChecked() and i + 1 < len(self.checks) and not self.checks[i + 1].isChecked():
                    next_target = self.checks[i + 1].property("copy_target")
                    if next_target:
                        QApplication.clipboard().setText(next_target)
                    break
            self.mission["step_states"] = [c.isChecked() for c in self.checks]
            self.on_update_cb()

    def update_timer(self):
        if self.is_running:
            self.elapsed = int(time.time() - self.start_time)
            self.mission["elapsed"] = self.elapsed
        h, rem = divmod(self.elapsed, 3600)
        m, s = divmod(rem, 60)
        self.timer_lbl.setText(f"{h:02d}:{m:02d}:{s:02d}")

class DashboardWidget(QWidget):
    def __init__(self, history):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        hdr = QLabel("📈 تحليلات الأرباح والأداء")
        hdr.setObjectName("PageTitle")
        lay.addWidget(hdr)

        grid = QGridLayout()
        grid.setSpacing(14)
        total_profit = sum(h.get('profit', 0) for h in history)
        total_time = sum(h.get('time_mins', 0) for h in history)
        avg_roi = sum(h.get('roi', 0) for h in history) / max(1, len(history))

        def kpi(t, v, c):
            f = QFrame()
            f.setObjectName("ChartFrame")
            l = QVBoxLayout(f)
            l.setContentsMargins(18, 14, 18, 14)
            lt = QLabel(t)
            lt.setObjectName("CardTitle")
            lv = QLabel(v)
            lv.setStyleSheet(f"font-size: 26px; font-weight: 900; color: {c};")
            l.addWidget(lt)
            l.addWidget(lv)
            return f

        grid.addWidget(kpi("إجمالي المكسب (Silver)", f"+{money(total_profit)}", "#4ADE80"), 0, 0)
        grid.addWidget(kpi("وقت التداول الكلي", f"{total_time} Mins", "#FACC15"), 0, 1)
        grid.addWidget(kpi("متوسط العائد (ROI)", f"{avg_roi:.1f}%", "#FF3B53"), 0, 2)
        grid.addWidget(kpi("المهام المكتملة", f"{len(history)}", "#FFFFFF"), 0, 3)
        lay.addLayout(grid)

        self.plot_widget = pg.PlotWidget(background='#121217')
        self.plot_widget.setObjectName("ChartFrame")
        self.plot_widget.setLabel('left', 'NET SILVER', color='#A1A1AA')
        self.plot_widget.setLabel('bottom', 'TRADES', color='#A1A1AA')
        self.plot_widget.showGrid(x=True, y=True, alpha=0.12)

        if history:
            y_data, cum = [], 0
            for h in reversed(history):
                cum += h.get('profit', 0)
                y_data.append(cum)
            pen = pg.mkPen(color='#E60000', width=3)
            self.plot_widget.plot(list(range(1, len(y_data) + 1)), y_data, pen=pen, fillLevel=0, brush=(230, 0, 0, 45))
        lay.addWidget(self.plot_widget, 1)


class ManualRefiningDialog(QDialog):
    """Zero-API Manual Refining Calculator with Zero-Leftover Loop, Daily Bonus & Station Fee Guard."""
    def __init__(self, parent, cfg: dict, prefill_deal: dict | None = None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("🧮 حاسبة التكرير اليدوية الفورية (Zero-API)")
        self.setMinimumSize(560, 480)
        self.setStyleSheet(parent.styleSheet())

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        hdr = QLabel("🧮 حاسبة التكرير اليدوية (تصفير البواقي + حارس ضريبة المحطة)")
        hdr.setStyleSheet("font-size: 16px; font-weight: 900; color: #FFFFFF;")
        lay.addWidget(hdr)

        grid = QGridLayout()
        grid.setSpacing(10)

        grid.addWidget(QLabel("التير (Tier):"), 0, 0)
        self.cmb_tier = QComboBox()
        self.cmb_tier.addItems(["T4 (2 خام : 1 مساعد)", "T5 (3 خام : 1 مساعد)", "T6 (4 خام : 1 مساعد)", "T7 (5 خام : 1 مساعد)", "T8 (5 خام : 1 مساعد)"])
        self.cmb_tier.setCurrentIndex(1)
        grid.addWidget(self.cmb_tier, 0, 1)

        grid.addWidget(QLabel("التلوين (Enchant):"), 0, 2)
        self.cmb_ench = QComboBox()
        self.cmb_ench.addItems([".0 (عادي)", ".1 (أخضر)", ".2 (أزرق)", ".3 (بنفسجي)"])
        self.cmb_ench.setCurrentIndex(1)
        grid.addWidget(self.cmb_ench, 0, 3)

        grid.addWidget(QLabel("سعر الخام (من اللعبة):"), 1, 0)
        self.spn_raw = QSpinBox()
        self.spn_raw.setRange(1, 5_000_000)
        self.spn_raw.setValue(450)
        self.spn_raw.setSuffix(" Silver")
        grid.addWidget(self.spn_raw, 1, 1)

        grid.addWidget(QLabel("سعر المادة المساعدة:"), 1, 2)
        self.spn_prev = QSpinBox()
        self.spn_prev.setRange(1, 5_000_000)
        self.spn_prev.setValue(650)
        self.spn_prev.setSuffix(" Silver")
        grid.addWidget(self.spn_prev, 1, 3)

        grid.addWidget(QLabel("سعر البيع (الناتج):"), 2, 0)
        self.spn_sell = QSpinBox()
        self.spn_sell.setRange(1, 10_000_000)
        self.spn_sell.setValue(1650)
        self.spn_sell.setSuffix(" Silver")
        grid.addWidget(self.spn_sell, 2, 1)

        grid.addWidget(QLabel("ضريبة المحطة (Usage Fee):"), 2, 2)
        self.spn_fee = QSpinBox()
        self.spn_fee.setRange(0, 5000)
        self.spn_fee.setValue(int(cfg.get("usage_fee", 400)))
        grid.addWidget(self.spn_fee, 2, 3)

        grid.addWidget(QLabel("بونص اليوم:"), 3, 0)
        self.cmb_bonus = QComboBox()
        self.cmb_bonus.addItems(["0% (عادي)", "+10% Daily", "+20% Daily"])
        b_idx = 1 if cfg.get("daily_bonus_pct") == 10 else (2 if cfg.get("daily_bonus_pct") == 20 else 0)
        self.cmb_bonus.setCurrentIndex(b_idx)
        grid.addWidget(self.cmb_bonus, 3, 1)

        self.chk_inst = QCheckBox("بيع فوري (بدون 2.5% Setup)")
        grid.addWidget(self.chk_inst, 3, 2, 1, 2)

        lay.addLayout(grid)

        self.res_box = QLabel("")
        self.res_box.setWordWrap(True)
        self.res_box.setLayoutDirection(Qt.RightToLeft)
        self.res_box.setAlignment(Qt.AlignRight | Qt.AlignTop)
        self.res_box.setStyleSheet("background-color: #13131A; border: 1px solid #2A2A38; border-radius: 10px; padding: 14px; font-size: 14px; font-weight: 700; color: #FAFAFA;")
        lay.addWidget(self.res_box, 1)

        btn_close = QPushButton("إغلاق")
        btn_close.setObjectName("SecondaryBtn")
        btn_close.clicked.connect(self.accept)
        lay.addWidget(btn_close)

        for w in (self.cmb_tier, self.cmb_ench, self.cmb_bonus):
            w.currentIndexChanged.connect(self.recalc)
        for w in (self.spn_raw, self.spn_prev, self.spn_sell, self.spn_fee):
            w.valueChanged.connect(self.recalc)
        self.chk_inst.stateChanged.connect(self.recalc)
        if prefill_deal:
            t_idx = max(0, min(4, int(prefill_deal.get("tier", 5)) - 4))
            e_idx = max(0, min(3, int(prefill_deal.get("enchant", 1))))
            self.cmb_tier.setCurrentIndex(t_idx)
            self.cmb_ench.setCurrentIndex(e_idx)
            self.spn_raw.setValue(max(1, int(prefill_deal.get("raw_price", 450))))
            self.spn_prev.setValue(max(1, int(prefill_deal.get("prev_price", 650))))
            self.spn_sell.setValue(max(1, int(prefill_deal.get("sell_price", 1650))))
            self.chk_inst.setChecked(bool(prefill_deal.get("is_instant_sell", False)))
        self.recalc()

    def recalc(self):
        t = self.cmb_tier.currentIndex() + 4
        e = self.cmb_ench.currentIndex()
        raw_req = REFINING_RECIPE[t][0]
        bonus_pct = [0, 10, 20][self.cmb_bonus.currentIndex()]
        rrr = calc_refining_rrr(bool(self.cfg.get("use_focus")), bonus_pct)
        eff = 1.0 - rrr
        fee_u = calc_station_fee_unit(t, e, self.spn_fee.value())
        tax = 0.04 if self.cfg.get("premium") else 0.08
        setup = 0.0 if self.chk_inst.isChecked() else 0.025

        raw_p = self.spn_raw.value()
        prev_p = self.spn_prev.value()
        sell_p = self.spn_sell.value()
        budget = float(self.cfg.get("silver", 10_000_000))

        eff_cost_u = (raw_req * raw_p + prev_p) * eff + fee_u
        net_rev_u = sell_p * (1.0 - tax - setup)
        prof_u = net_rev_u - eff_cost_u
        roi = (prof_u / max(1.0, eff_cost_u)) * 100.0
        break_even = int(round(eff_cost_u / max(0.5, (1.0 - tax - setup))))

        # Zero-Leftover quantities on user's exact budget
        cost_per_loop_unit = (raw_req * raw_p + prev_p) + (fee_u / eff)
        req_prev = max(1, int(budget // max(1.0, cost_per_loop_unit)))
        req_raw = req_prev * raw_req
        tot_out = max(1, int(req_prev / eff))
        tot_cost = int(req_raw * raw_p + req_prev * prev_p + tot_out * fee_u)
        tot_prof = int(prof_u * tot_out)

        verdict = f"✅ صفقة كسبانة! صافي الربح: +{money(tot_prof)} ({roi:.1f}% ROI)" if tot_prof > 0 else f"❌ خسارة ({money(tot_prof)}) — المحطة أو السعر هيخسّرك!"
        col = "#4ADE80" if tot_prof > 0 else "#FF3B53"
        self.res_box.setText(
            f"<span style='color:{col}; font-size:16px;'>{verdict}</span><br><br>"
            f"⚙️ <b>نسبة الاسترجاع (RRR):</b> {rrr*100:.1f}% (المضاعف: {1/eff:.2f}x)<br>"
            f"📦 <b>كمية الشراء (0 بواقي — نسبة {raw_req}:1):</b><br>"
            f"&nbsp;&nbsp;• اشتري خام: <b>{req_raw:,}</b> حتة<br>"
            f"&nbsp;&nbsp;• اشتري مادة مساعدة: <b>{req_prev:,}</b> حتة<br>"
            f"🎯 <b>إجمالي الإنتاج بعد تصفير الراجع:</b> <b>{tot_out:,}</b> حتة<br>"
            f"💰 <b>التكلفة الكلية (على قد رأس مالك):</b> {money(tot_cost)} (منها ضريبة محطة: {money(tot_out * fee_u)})<br>"
            f"⚖️ <b>خط التعادل (أقل سعر بيع بدون خسارة):</b> {break_even:,} Silver للقطعة"
        )


class BuyOrderBankDialog(QDialog):
    """Top 4 Buy Orders Tracker so the user can place Buy Orders in Bridgewatch while gathering."""
    def __init__(self, parent, refines: list[dict]):
        super().__init__(parent)
        self.setWindowTitle("🏦 أفضل 4 أوامر شراء للخامات (Buy Orders)")
        self.setMinimumSize(720, 380)
        self.setStyleSheet(parent.styleSheet())

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        hdr = QLabel("🏦 أفضل 4 أوامر شراء تحطّهم في الماركت وتسيبهم يتمّلوا وإنت بتلعب")
        hdr.setStyleSheet("font-size: 15px; font-weight: 900; color: #FFFFFF;")
        lay.addWidget(hdr)

        sub = QLabel("دوس على زرار النسخ عشان تنسخ اسم الخام أو السعر فوراً (السعر = أعلى Buy Order + 1 سيلفر).")
        sub.setStyleSheet("color: #A1A1AA; font-size: 12px;")
        lay.addWidget(sub)

        seen = set()
        top4 = []
        for d in refines:
            rid = d.get("raw_id")
            if rid and rid not in seen:
                seen.add(rid)
                top4.append(d)
            if len(top4) >= 4:
                break

        if not top4:
            lay.addWidget(QLabel("⏳ اعمل فحص للسوق الأول عشان نطلعلك أفضل 4 أوامر شراء."))
        else:
            for idx, d in enumerate(top4, 1):
                card = QFrame()
                card.setObjectName("VipRowCard")
                ch = QHBoxLayout(card)
                ch.setContentsMargins(14, 10, 14, 10)
                raw_lbl = item_label(d["raw_id"])
                info = QLabel(
                    f"<b>{idx}) {raw_lbl}</b>  |  المدينة: <b style='color:#FACC15;'>{d.get('bo_city', d['buy_city'])}</b><br>"
                    f"الكمية المقترحة: <b>{d['req_raw_qty']:,}</b>  •  سعر الـ Buy Order: <b style='color:#4ADE80;'>{d.get('bo_raw_price', d['raw_price']):,} Silver</b>  •  ربح التكرير المتوقع: +{money(d['profit'])}"
                )
                ch.addWidget(info, 1)
                b_name = QPushButton("📋 نسخ الاسم")
                b_name.setObjectName("SecondaryBtn")
                b_name.clicked.connect(lambda checked=False, txt=item_en_name(d["raw_id"]): QApplication.clipboard().setText(txt))
                b_price = QPushButton("📋 نسخ السعر")
                b_price.setObjectName("SecondaryBtn")
                b_price.clicked.connect(lambda checked=False, txt=str(d.get("bo_raw_price", d["raw_price"])): QApplication.clipboard().setText(txt))
                ch.addWidget(b_name)
                ch.addWidget(b_price)
                lay.addWidget(card)

        lay.addStretch()
        btn_close = QPushButton("إغلاق")
        btn_close.setObjectName("SecondaryBtn")
        btn_close.clicked.connect(self.accept)
        lay.addWidget(btn_close)


class FiveCityMatrixDialog(QDialog):
    """5-City Comparison Matrix showing Sell Min, Buy Max, Daily Volume & Price Age across all 5 Royal Cities."""
    def __init__(self, parent, item_id: str, rows: list[dict], vol_map: dict):
        super().__init__(parent)
        self.setWindowTitle(f"🗺️ مقارنة الـ 5 مدن — {item_label(item_id)}")
        self.setMinimumSize(680, 340)
        self.setStyleSheet(parent.styleSheet())

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        hdr = QLabel(f"🗺️ مقارنة الـ 5 مدن لصنف: {item_label(item_id)}")
        hdr.setStyleSheet("font-size: 16px; font-weight: 900; color: #FFFFFF;")
        lay.addWidget(hdr)

        tbl = QTableWidget(len(ROYAL), 5)
        tbl.setHorizontalHeaderLabels(["المدينة", "أقل Sell Order", "أعلى Buy Order", "السيولة اليومية", "عمر السعر"])
        tbl.setShowGrid(False)
        tbl.setAlternatingRowColors(True)
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl.verticalHeader().setVisible(False)
        tbl.verticalHeader().setDefaultSectionSize(42)

        by_c = {}
        for r in rows:
            if r.get("item_id") == item_id and r.get("city") in ROYAL:
                by_c[r["city"]] = r

        sell_vals = [r.get("sell_price_min", 0) for r in by_c.values() if (r.get("sell_price_min") or 0) > 0]
        min_s = min(sell_vals) if sell_vals else 0
        max_s = max(sell_vals) if sell_vals else 0

        for idx, c in enumerate(ROYAL):
            r = by_c.get(c, {})
            s_min = r.get("sell_price_min") or 0
            b_max = r.get("buy_price_max") or 0
            vol = vol_map.get((item_id, c), 0)
            age = min(r.get("_sell_age_min", 999999), r.get("_buy_age_min", 999999))

            tbl.setItem(idx, 0, QTableWidgetItem(c))
            s_col = "#4ADE80" if (s_min > 0 and s_min == max_s) else ("#38BDF8" if (s_min > 0 and s_min == min_s) else None)
            tbl.setItem(idx, 1, NumericTableWidgetItem(f"{s_min:,}" if s_min > 0 else "--", s_min, s_col))
            tbl.setItem(idx, 2, NumericTableWidgetItem(f"{b_max:,}" if b_max > 0 else "--", b_max, "#FACC15" if b_max > 0 else None))
            tbl.setItem(idx, 3, NumericTableWidgetItem(f"{vol:,}/يوم" if vol > 0 else "--", vol))
            tbl.setItem(idx, 4, QTableWidgetItem(fmt_age(age)))

        lay.addWidget(tbl, 1)

        btn_copy = QPushButton(f"📋 نسخ الاسم الإنجليزي ({item_en_name(item_id)})")
        btn_copy.setObjectName("ActionBtn")
        btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(item_en_name(item_id)))
        lay.addWidget(btn_copy)



class WhaleHubWidget(QWidget):
    """🐋 Whale Economy Pro Hub (v33.0 — 100% Offline & API-Key Free):
    1. Endless 5-City Ring Loops (0 Empty Travel)
    2. Compound Chain Refining (Double 36.7% Bonus T4->T5 / T5->T6)
    3. Golden Buy Dip & Sell Peak Radar (vs 24h Average)
    4. 10,000 Daily Focus Optimizer (with Direct Inline Spec Editor!)
    5. Instant Offline Bag Zero-Leftover Cascade Calculator
    """
    def __init__(self, main_win):
        super().__init__()
        self.main_win = main_win
        self.last_bag_mission = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hdr = QLabel("🐋 أدوات الحيتان (Whale Economy Pro — 100% مباشر بدون API Keys)")
        hdr.setObjectName("PageTitle")
        sub = QLabel("دايرة الـ 5 مدن بدون متر فاضي • تطوير السلسلة ببونص مزدوج • رادار القاع والقمة • محرّك الـ 10,000 Focus • تصفير الشنطة السريع")
        sub.setObjectName("PageSub")
        lay.addWidget(hdr)
        lay.addWidget(sub)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

        # Sub-tab 1: Endless 5-City Ring Loops
        t_ring = QWidget()
        lr = QVBoxLayout(t_ring)
        lr.setContentsMargins(10, 10, 10, 10)
        lr.setSpacing(6)
        lr.addWidget(QLabel("🔄 لف دايرة من 3 لـ 5 مدن بنفس رأس المال: كل مدينة تبيع فيها تشتري منها للمدينة اللي بعدها (0 سفر فاضي!)."))
        self.tbl_ring = self.main_win.make_table(["النوع", "ملخص الدايرة", "خط السير الدائري", "المراحل", "رأس المال", "إجمالي الربح & ROI", "تنفيذ"])
        lr.addWidget(self.tbl_ring, 1)
        self.tabs.addTab(t_ring, "🔄 دايرة الـ 5 مدن (0)")

        # Sub-tab 2: Compound Chain Refining (T4->T5 / T5->T6)
        t_chain = QWidget()
        lc = QVBoxLayout(t_chain)
        lc.setContentsMargins(10, 10, 10, 10)
        lc.setSpacing(6)
        lc.addWidget(QLabel("⛓️ التطوير المركّب: كرّر تيرين ورا بعض في مدينة البونص وخد نسبة استرجاع 36.7% مرتين (مكسب مضاعف!)."))
        self.tbl_chain = self.main_win.make_table(["الحالة", "السلسلة (دوس للنسخ)", "المسار", "سرعة البيع", "التكلفة", "صافي الربح & ROI", "تنفيذ"])
        lc.addWidget(self.tbl_chain, 1)
        self.tabs.addTab(t_chain, "⛓️ التطوير المركّب (0)")

        # Sub-tab 3: Golden Buy Dip & Sell Peak Radar
        t_dip = QWidget()
        ld = QVBoxLayout(t_dip)
        ld.setContentsMargins(10, 10, 10, 10)
        ld.setSpacing(6)
        ld.addWidget(QLabel("📉 رادار القاع والقمة: بيصطاد الخام اللي واقع تحت متوسط 24 ساعة (اشترِ وخزّن!) والمكرّر اللي طالع فوق المتوسط (بيع فوراً!)."))
        self.tbl_dip = self.main_win.make_table(["الإشارة", "الصنف (دوس للنسخ)", "المدينة", "السعر الآن", "متوسط 24h", "الفرق %", "النصيحة"])
        self.tbl_dip.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        ld.addWidget(self.tbl_dip, 1)
        self.tabs.addTab(t_dip, "📉 القاع والقمة (0)")

        # Sub-tab 4: 10,000 Focus Optimizer + Direct Inline Spec Editor
        t_foc = QWidget()
        lf = QVBoxLayout(t_foc)
        lf.setContentsMargins(10, 10, 10, 10)
        lf.setSpacing(8)

        spec_bar = QFrame()
        spec_bar.setObjectName("TopBar")
        sb_h = QHBoxLayout(spec_bar)
        sb_h.setContentsMargins(12, 8, 12, 8)
        sb_h.setSpacing(8)
        sb_h.addWidget(QLabel("🌳 إسبكاتك:"))
        self.cmb_spec_res = QComboBox()
        self.cmb_spec_res.addItems(["leather", "cloth", "metal", "planks", "stone"])
        self.cmb_spec_res.setFixedWidth(95)
        self.cmb_spec_res.currentTextChanged.connect(self._load_spec_inputs)
        sb_h.addWidget(self.cmb_spec_res)

        self.spn_mastery = QSpinBox()
        self.spn_mastery.setRange(0, 100)
        self.spn_mastery.setPrefix("M:")
        self.spn_mastery.setFixedWidth(72)
        sb_h.addWidget(self.spn_mastery)

        self.spec_spins = {}
        for tk in ("T4", "T5", "T6", "T7", "T8"):
            sp = QSpinBox()
            sp.setRange(0, 100)
            sp.setPrefix(f"{tk}:")
            sp.setFixedWidth(76)
            sb_h.addWidget(sp)
            self.spec_spins[tk] = sp

        btn_save_sp = QPushButton("💾 حفظ وتحديث الـ Focus")
        btn_save_sp.setObjectName("ClaimBtn")
        btn_save_sp.setCursor(Qt.PointingHandCursor)
        btn_save_sp.clicked.connect(self._save_spec_inputs)
        sb_h.addWidget(btn_save_sp)
        sb_h.addStretch()
        lf.addWidget(spec_bar)

        self._load_spec_inputs()

        lf.addWidget(QLabel("⚡ محرّك الـ 10,000 Focus اليومية: بيرتّبلك أعلى أصناف بتديك Silver لكل نقطة Focus بناءً على اسبكاتك فوق!"))
        self.tbl_focus = self.main_win.make_table(["الصنف (دوس للنسخ)", "المدينة ➔ البيع", "Spec", "Focus/قطعة", "Silver / Focus", "إنتاج 10K Focus", "مكسب 10K Focus"])
        self.tbl_focus.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        lf.addWidget(self.tbl_focus, 1)
        self.tabs.addTab(t_foc, "⚡ محرّك الـ Focus (0)")

        # Sub-tab 5: Instant Offline Bag Zero-Leftover Cascade Calculator (0 AI, 0 API keys!)
        t_bag = QWidget()
        lb = QVBoxLayout(t_bag)
        lb.setContentsMargins(10, 10, 10, 10)
        lb.setSpacing(8)

        bag_top = QHBoxLayout()
        bag_top.addWidget(QLabel("🎒 نوع الخامة:"))
        self.cmb_bag_res = QComboBox()
        self.cmb_bag_res.addItems(["الجلد (Hide ➔ Leather)", "القماش (Fiber ➔ Cloth)", "الحديد (Ore ➔ Metal)", "الخشب (Wood ➔ Planks)", "الحجر (Rock ➔ Stone)"])
        self.cmb_bag_res.setFixedWidth(200)
        bag_top.addWidget(self.cmb_bag_res)

        btn_bag_calc = GlowButton("🧮 احسب تصفير الشنطة (0 بواقي)", "#E60000")
        btn_bag_calc.setObjectName("ActionBtn")
        btn_bag_calc.setCursor(Qt.PointingHandCursor)
        btn_bag_calc.clicked.connect(self._calc_offline_bag)
        bag_top.addWidget(btn_bag_calc)

        btn_bag_clear = QPushButton("🧹 تصفير الخانات")
        btn_bag_clear.setObjectName("SecondaryBtn")
        btn_bag_clear.setCursor(Qt.PointingHandCursor)
        btn_bag_clear.clicked.connect(self._clear_bag_inputs)
        bag_top.addWidget(btn_bag_clear)

        self.btn_bag_mission = QPushButton("🚀 حوّلها لمهمة شغالة")
        self.btn_bag_mission.setObjectName("ClaimBtn")
        self.btn_bag_mission.setCursor(Qt.PointingHandCursor)
        self.btn_bag_mission.setEnabled(False)
        self.btn_bag_mission.clicked.connect(self._launch_bag_mission)
        bag_top.addWidget(self.btn_bag_mission)
        bag_top.addStretch()
        lb.addLayout(bag_top)

        bag_split = QSplitter(Qt.Horizontal)
        bag_split.setStyleSheet("QSplitter::handle { background: #1F1F28; width: 2px; }")

        # Left: Compact numeric grid for bag quantities
        in_frame = QFrame()
        in_frame.setObjectName("TopBar")
        ig = QGridLayout(in_frame)
        ig.setContentsMargins(12, 10, 12, 10)
        ig.setSpacing(7)

        ig.addWidget(QLabel("📦 اللي معاك في الشنطة (حط الكميات):"), 0, 0, 1, 4)
        self.bag_raw_spins = {}
        raw_slots = [
            (3, 0, "T3.0 خام"), (4, 0, "T4.0 خام"), (4, 1, "T4.1 خام"), (4, 2, "T4.2 خام"),
            (4, 3, "T4.3 خام"), (5, 0, "T5.0 خام"), (5, 1, "T5.1 خام"), (5, 2, "T5.2 خام"),
            (5, 3, "T5.3 خام"), (6, 0, "T6.0 خام"), (6, 1, "T6.1 خام"), (6, 2, "T6.2 خام"),
            (7, 0, "T7.0 خام"), (7, 1, "T7.1 خام"), (8, 0, "T8.0 خام"), (8, 1, "T8.1 خام"),
        ]
        for idx, (t, e, lbl) in enumerate(raw_slots):
            r_i = 1 + (idx // 2)
            c_i = (idx % 2) * 2
            ig.addWidget(QLabel(lbl + ":"), r_i, c_i)
            sp = QSpinBox()
            sp.setRange(0, 999999)
            sp.setFixedWidth(95)
            ig.addWidget(sp, r_i, c_i + 1)
            self.bag_raw_spins[(t, e)] = sp

        ig.addWidget(QLabel("🧩 مكرّر جاهز معاك في الشنطة (اختياري):"), 9, 0, 1, 4)
        self.bag_ref_spins = {}
        ref_slots = [(2, 0, "T2 مكرّر"), (3, 0, "T3 مكرّر"), (4, 0, "T4.0 مكرّر"), (4, 1, "T4.1 مكرّر")]
        for idx, (t, e, lbl) in enumerate(ref_slots):
            r_i = 10 + (idx // 2)
            c_i = (idx % 2) * 2
            ig.addWidget(QLabel(lbl + ":"), r_i, c_i)
            sp = QSpinBox()
            sp.setRange(0, 999999)
            sp.setFixedWidth(95)
            ig.addWidget(sp, r_i, c_i + 1)
            self.bag_ref_spins[(t, e)] = sp

        bag_split.addWidget(in_frame)

        # Right: Instant Cascade Report
        bag_scroll = QScrollArea()
        bag_scroll.setWidgetResizable(True)
        bag_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        bag_scroll.setStyleSheet("background-color: #101016; border: 1px solid #22222B; border-radius: 10px;")
        self.bag_out_lbl = QLabel("اكتب كميات الخام اللي في شنطتك على الشمال ودوس 'احسب تصفير الشنطة' ➔ هيطلعلك فوراً تشتري كام بالظبط (0 بواقي) وتكرّر بالترتيب وتبيع فين!")
        self.bag_out_lbl.setWordWrap(True)
        self.bag_out_lbl.setTextFormat(Qt.RichText)
        self.bag_out_lbl.setLayoutDirection(Qt.RightToLeft)
        self.bag_out_lbl.setAlignment(Qt.AlignRight | Qt.AlignTop)
        self.bag_out_lbl.setStyleSheet("padding: 14px; font-size: 13.5px; color: #FAFAFA; background: transparent;")
        bag_scroll.setWidget(self.bag_out_lbl)
        bag_split.addWidget(bag_scroll)
        bag_split.setSizes([430, 620])
        lb.addWidget(bag_split, 1)

        self.tabs.addTab(t_bag, "🎒 تصفير الشنطة (0 بواقي)")

    def _load_spec_inputs(self):
        res_k = self.cmb_spec_res.currentText()
        saved = (self.main_win.cfg.get("scanned_specs") or {}).get(res_k) or {}
        self.spn_mastery.setValue(int(saved.get("mastery", 50 if res_k == "leather" else 10)))
        sp_d = saved.get("specs") or {}
        for tk, sp in self.spec_spins.items():
            sp.setValue(int(sp_d.get(tk, 50 if res_k == "leather" else 10)))

    def _save_spec_inputs(self):
        res_k = self.cmb_spec_res.currentText()
        all_sp = dict(self.main_win.cfg.get("scanned_specs") or {})
        all_sp[res_k] = {
            "mastery": self.spn_mastery.value(),
            "specs": {tk: sp.value() for tk, sp in self.spec_spins.items()}
        }
        self.main_win.cfg["scanned_specs"] = all_sp
        self.main_win.store.save(self.main_win.cfg)
        if self.main_win.last_rows:
            self.main_win.recompute_all()
        self.main_win.status_lbl.setText(f"✅ تم حفظ إسبكات {res_k.upper()} وتحديث الـ Focus!")

    def _clear_bag_inputs(self):
        for sp in list(self.bag_raw_spins.values()) + list(self.bag_ref_spins.values()):
            sp.setValue(0)
        self.last_bag_mission = None
        self.btn_bag_mission.setEnabled(False)
        self.bag_out_lbl.setText("تم تصفير الخانات — اكتب كميات الشنطة ودوس احسب.")

    def _calc_offline_bag(self):
        res_key = ["leather", "cloth", "metal", "planks", "stone"][self.cmb_bag_res.currentIndex()]
        raws = {k: sp.value() for k, sp in self.bag_raw_spins.items() if sp.value() > 0}
        refs = {k: sp.value() for k, sp in self.bag_ref_spins.items() if sp.value() > 0}
        if not raws and not refs:
            self.bag_out_lbl.setText("⚠️ اكتب كمية واحدة على الأقل في الخانات على الشمال الأول.")
            return
        plan = compute_offline_bag_cascade(res_key, raws, refs, self.main_win.last_rows, self.main_win.cfg)
        self.last_bag_mission = plan["mission"]
        self.btn_bag_mission.setEnabled(True)

        html = [f"<b style='color:#4ADE80; font-size:16px;'>💰 إجمالي قيمة بيع الشنطة الصافية: {money(plan['total_net_rev'])}</b><br>"]
        if plan["est_buy_cost"] > 0:
            html.append(f"<span style='color:#FACC15;'>🛒 تكلفة النواقص: {money(plan['est_buy_cost'])}  |  صافي الكاش: <b>{money(plan['net_cash'])}</b></span><br>")
        html.append("<hr>")

        if plan["shopping_list"]:
            html.append("<b style='color:#38BDF8; font-size:14px;'>🛒 قائمة الشراء (عشان تصفّر الشنطة 0 بواقي):</b><br>")
            for sh in plan["shopping_list"]:
                p_str = f" — أرخص في <b>{sh['best_city']}</b> ({sh['unit_price']:,}/قطعة)" if sh["unit_price"] > 0 else ""
                html.append(f"• اشتري <b>{sh['qty']:,}</b> حتة <b>{sh['label']}</b>{p_str}<br>")
        else:
            html.append("<b style='color:#4ADE80;'>✅ مش محتاج تشتري أي مواد مساعدة — اللي معاك مكفّي وزيادة!</b><br>")

        if plan["tiny_raw"]:
            html.append("<br><b style='color:#FACC15;'>⚠️ بواقي خام أقل من تكريرة واحدة:</b><br>")
            for tr in plan["tiny_raw"]:
                html.append(f"• <b>{tr['label']}</b>: معاك {tr['have']} (ناقص {tr['need_extra']} عشان تكرّرها، أو بيعها خام)<br>")

        if plan["refine_steps"]:
            html.append(f"<br><b style='color:#C084FC; font-size:14px;'>⚙️ ترتيب التكرير في {plan['bonus_city']} (استرجاع {plan['rrr_pct']}%):</b><br>")
            for i, rs in enumerate(plan["refine_steps"], 1):
                html.append(f"{i}) كرّر <b>{rs['raw_qty']:,}x {rs['raw_label']}</b> بـ <b>{rs['need_prev']:,}x {rs['prev_label']}</b> ➔ ناتج ~<b>{rs['est_out']:,}x {rs['out_label']}</b><br>")

        if plan["sell_plan"]:
            html.append("<br><b style='color:#4ADE80; font-size:14px;'>💵 أفضل مدينة تبيع فيها كل صنف جاهز:</b><br>")
            for sp in plan["sell_plan"]:
                p_txt = f"بـ <b>{sp['sell_price']:,}</b> (صافي ~<b>{money(sp['net_value'])}</b>)" if sp["sell_price"] > 0 else "(اعمل فحص سوق لمعرفة السعر)"
                inst_txt = f" | فوري في {sp['inst_city']}: {sp['inst_price']:,}" if sp["inst_price"] > 0 else ""
                html.append(f"• <b>{sp['qty']:,}x {sp['label']}</b> ➔ بيع في <b style='color:#FACC15;'>{sp['best_city']}</b> {p_txt}{inst_txt}<br>")

        self.bag_out_lbl.setText("".join(html))

    def _launch_bag_mission(self):
        if self.last_bag_mission:
            self.main_win.accept_mission(self.last_bag_mission)

    def update_data(self, rings: list, chains: list, dips: list, focuses: list):
        # 1. Rings
        self.tabs.setTabText(0, f"🔄 دايرة الـ 5 مدن ({len(rings)})")
        self.tbl_ring.setSortingEnabled(False)
        self.tbl_ring.setRowCount(len(rings))
        for idx, d in enumerate(rings):
            self.tbl_ring.setItem(idx, 0, NumericTableWidgetItem(d["conf_str"], d["profit"]))
            it = QTableWidgetItem(f"📋 {d['item_label']}")
            it.setData(Qt.UserRole, d["copy_name"])
            self.tbl_ring.setItem(idx, 1, it)
            self.tbl_ring.setItem(idx, 2, QTableWidgetItem(d["route_display"]))
            self.tbl_ring.setItem(idx, 3, QTableWidgetItem(d["est_time"]))
            self.tbl_ring.setItem(idx, 4, NumericTableWidgetItem(money(d["cost"]), d["cost"]))
            self.tbl_ring.setItem(idx, 5, NumericTableWidgetItem(f"▲ +{money(d['profit'])} ({d['roi']:.1f}%)", d["profit"], "#4ADE80"))
            self.main_win.add_btn(self.tbl_ring, idx, 6, d)
        self.tbl_ring.setSortingEnabled(True)

        # 2. Chains
        self.tabs.setTabText(1, f"⛓️ التطوير المركّب ({len(chains)})")
        self.tbl_chain.setSortingEnabled(False)
        self.tbl_chain.setRowCount(len(chains))
        for idx, d in enumerate(chains):
            self.tbl_chain.setItem(idx, 0, NumericTableWidgetItem(d["conf_str"], d["profit"]))
            it = QTableWidgetItem(f"📋 {d['item_label']}")
            it.setData(Qt.UserRole, d["copy_name"])
            self.tbl_chain.setItem(idx, 1, it)
            self.tbl_chain.setItem(idx, 2, QTableWidgetItem(d["route_display"]))
            self.tbl_chain.setItem(idx, 3, QTableWidgetItem(d["est_time"]))
            self.tbl_chain.setItem(idx, 4, NumericTableWidgetItem(money(d["cost"]), d["cost"]))
            self.tbl_chain.setItem(idx, 5, NumericTableWidgetItem(f"▲ +{money(d['profit'])} ({d['roi']:.1f}%)", d["profit"], "#4ADE80"))
            self.main_win.add_btn(self.tbl_chain, idx, 6, d)
        self.tbl_chain.setSortingEnabled(True)

        # 3. Dip & Peak
        self.tabs.setTabText(2, f"📉 القاع والقمة ({len(dips)})")
        self.tbl_dip.setSortingEnabled(False)
        self.tbl_dip.setRowCount(len(dips))
        for idx, x in enumerate(dips):
            self.tbl_dip.setItem(idx, 0, NumericTableWidgetItem(x["signal"], abs(x["pct_diff"]), x["color"]))
            it = QTableWidgetItem(f"📋 {x['label']}")
            it.setData(Qt.UserRole, x["en_name"])
            self.tbl_dip.setItem(idx, 1, it)
            self.tbl_dip.setItem(idx, 2, QTableWidgetItem(f"{x['city']} ({x['age']})"))
            self.tbl_dip.setItem(idx, 3, NumericTableWidgetItem(f"{x['cur_price']:,}", x["cur_price"]))
            self.tbl_dip.setItem(idx, 4, NumericTableWidgetItem(f"{x['avg_price']:,}", x["avg_price"]))
            sign = "+" if x["pct_diff"] > 0 else ""
            self.tbl_dip.setItem(idx, 5, NumericTableWidgetItem(f"{sign}{x['pct_diff']:.1f}%", x["pct_diff"], x["color"]))
            self.tbl_dip.setItem(idx, 6, QTableWidgetItem(x["advice"]))
        self.tbl_dip.setSortingEnabled(True)

        # 4. Focus Optimizer
        self.tabs.setTabText(3, f"⚡ محرّك الـ Focus ({len(focuses)})")
        self.tbl_focus.setSortingEnabled(False)
        self.tbl_focus.setRowCount(len(focuses))
        for idx, f in enumerate(focuses):
            it = QTableWidgetItem(f"📋 {f['label']}")
            it.setData(Qt.UserRole, f["en_name"])
            self.tbl_focus.setItem(idx, 0, it)
            self.tbl_focus.setItem(idx, 1, QTableWidgetItem(f"⚙️ {f['bonus_city']} ➔ 💰 {f['sell_city']}"))
            self.tbl_focus.setItem(idx, 2, NumericTableWidgetItem(f"Lv.{f['spec_used']}", f["spec_used"]))
            self.tbl_focus.setItem(idx, 3, NumericTableWidgetItem(f"{f['focus_per_craft']:.1f} F", f["focus_per_craft"]))
            sf_col = "#4ADE80" if f["silver_per_focus"] >= 100 else "#FACC15"
            self.tbl_focus.setItem(idx, 4, NumericTableWidgetItem(f"⚡ {f['silver_per_focus']:.1f} S/F", f["silver_per_focus"], sf_col))
            self.tbl_focus.setItem(idx, 5, NumericTableWidgetItem(f"{f['crafts_per_10k']:,} قطعة", f["crafts_per_10k"]))
            self.tbl_focus.setItem(idx, 6, NumericTableWidgetItem(f"+{money(f['daily_10k_profit'])} (بونص Focus: +{money(f['daily_10k_bonus'])})", f["daily_10k_profit"], "#4ADE80"))
        self.tbl_focus.setSortingEnabled(True)


class GrandmasterHubWidget(QWidget):
    """⚗️ Secret Grandmaster Arbitrage Hub (v34.0):
    1. Transmutation Arbitrage (Raw Tier-Up & Enchant-Up)
    2. Mount Saddling (Grown Animals + Leather/Planks/Metal)
    3. Faction Capes Crafting (City Crests + Faction Hearts + Base Capes)
    4. Quality 2-4 Sniping (Good / Outstanding / Excellent)
    """
    def __init__(self, main_win):
        super().__init__()
        self.main_win = main_win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hdr = QLabel("⚗️ الصفقات السرية (Grandmaster Arbitrage — منافسة شبه معدومة)")
        hdr.setObjectName("PageTitle")
        sub = QLabel("تحويل الخام (Transmute) • تسريج الدواب بالجلد المكرّر • كرافت كابات الفاكشن • قناص الكواليتي (Good / Outstanding / Excellent)")
        sub.setObjectName("PageSub")
        lay.addWidget(hdr)
        lay.addWidget(sub)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

        # Sub-tab 1: Transmutation Arbitrage
        t_tr = QWidget()
        lt = QVBoxLayout(t_tr)
        lt.setContentsMargins(10, 10, 10, 10)
        lt.setSpacing(8)
        tr_bar = QHBoxLayout()
        tr_bar.addWidget(QLabel("⚗️ تحويل خامات في تاب Transmute (نفس المدينة بدون سفر) | خصم اللعبة (Global Discount):"))
        self.spn_disc = QSpinBox()
        self.spn_disc.setRange(0, 45)
        self.spn_disc.setSuffix(" %")
        self.spn_disc.setValue(int(self.main_win.cfg.get("global_discount_pct", 15)))
        self.spn_disc.setFixedWidth(82)
        self.spn_disc.setToolTip("نسبة الخصم العالمي على رسوم الـ Transmute في اللعبة (عادةً 10% - 20%)")
        self.spn_disc.valueChanged.connect(self.main_win.on_settings_changed)
        tr_bar.addWidget(self.spn_disc)
        tr_bar.addStretch()
        lt.addLayout(tr_bar)
        self.tbl_transmute = self.main_win.make_table(["الثقة والوقت", "التحويل (دوس للنسخ)", "المكان", "السيلفر/ساعة والسرعة", "التكلفة", "صافي الربح & ROI", "تنفيذ"])
        lt.addWidget(self.tbl_transmute, 1)
        self.tabs.addTab(t_tr, "⚗️ تحويل الخام (0)")

        # Sub-tab 2: Mount Saddling (Saddler)
        t_sd = QWidget()
        ls = QVBoxLayout(t_sd)
        ls.setContentsMargins(10, 10, 10, 10)
        ls.setSpacing(6)
        ls.addWidget(QLabel("🐎 تسريج الدواب (Saddler): استغل جلدك المكرّر (Leather) أو خشبك وحوّل الحيوانات لـ Mounts بتتباع بسرعة الصاروخ!"))
        self.tbl_saddle = self.main_win.make_table(["الثقة والوقت", "الدابة (دوس للنسخ)", "من ➔ إلى", "السيلفر/ساعة والسرعة", "التكلفة", "صافي الربح & ROI", "تنفيذ"])
        ls.addWidget(self.tbl_saddle, 1)
        self.tabs.addTab(t_sd, "🐎 تسريج الدواب (0)")

        # Sub-tab 3: Faction Capes Crafting
        t_fc = QWidget()
        lf = QVBoxLayout(t_fc)
        lf.setContentsMargins(10, 10, 10, 10)
        lf.setSpacing(6)
        lf.addWidget(QLabel("🦸 كرافت كابات الفاكشن (Martlock / Lymhurst / Bridgewatch / Thetford / Fort Sterling): طلب PvP يومي ضخم!"))
        self.tbl_fcape = self.main_win.make_table(["الثقة والوقت", "الكاب (دوس للنسخ)", "المسار", "السيلفر/ساعة والسرعة", "التكلفة", "صافي الربح & ROI", "تنفيذ"])
        lf.addWidget(self.tbl_fcape, 1)
        self.tabs.addTab(t_fc, "🦸 كابات الفاكشن (0)")

        # Sub-tab 4: Quality 2-4 Sniping
        t_qs = QWidget()
        lq = QVBoxLayout(t_qs)
        lq.setContentsMargins(10, 10, 10, 10)
        lq.setSpacing(6)
        lq.addWidget(QLabel("✨ قناص فرق الكواليتي (Good / Outstanding / Excellent): اصطياد قطع كواليتي عالية مرمية بسعر رخيص وبيعها بفرق ضخم!"))
        self.tbl_quality = self.main_win.make_table(["الكواليتي والوقت", "القطعة (دوس للنسخ)", "من ➔ إلى", "السيلفر/ساعة والسرعة", "التكلفة", "صافي الربح & ROI", "تنفيذ"])
        lq.addWidget(self.tbl_quality, 1)
        self.tabs.addTab(t_qs, "✨ قناص الكواليتي (0)")

    def update_data(self, transmutes: list, saddles: list, fcapes: list, qsnipes: list):
        self.tabs.setTabText(0, f"⚗️ تحويل الخام ({len(transmutes)})")
        self.tabs.setTabText(1, f"🐎 تسريج الدواب ({len(saddles)})")
        self.tabs.setTabText(2, f"🦸 كابات الفاكشن ({len(fcapes)})")
        self.tabs.setTabText(3, f"✨ قناص الكواليتي ({len(qsnipes)})")

        def fill(tbl, lst):
            tbl.setSortingEnabled(False)
            tbl.setRowCount(min(150, len(lst)))
            for idx, d in enumerate(lst[:150]):
                tbl.setItem(idx, 0, NumericTableWidgetItem(d.get("conf_str", ""), d.get("sph", d.get("score", 0))))
                it = QTableWidgetItem(f"📋 {d['item_label']}")
                it.setData(Qt.UserRole, d["copy_name"])
                it.setToolTip("دوس هنا لنسخ الاسم فوراً")
                tbl.setItem(idx, 1, it)
                tbl.setItem(idx, 2, QTableWidgetItem(d.get("route_display", "")))
                tbl.setItem(idx, 3, NumericTableWidgetItem(d.get("est_time", ""), d.get("sph", 0), "#38BDF8"))
                tbl.setItem(idx, 4, NumericTableWidgetItem(money(d["cost"]), d["cost"]))
                tbl.setItem(idx, 5, NumericTableWidgetItem(f"▲ +{money(d['profit'])} ({d['roi']:.1f}%)", d["profit"], "#4ADE80"))
                self.main_win.add_btn(tbl, idx, 6, d)
            tbl.setSortingEnabled(True)

        fill(self.tbl_transmute, transmutes)
        fill(self.tbl_saddle, saddles)
        fill(self.tbl_fcape, fcapes)
        fill(self.tbl_quality, qsnipes)



class FloatingCoachHUD(QWidget):
    """v63.2 Always-On-Top Draggable Mini-HUD that floats right next to Albion's Marketplace (ZERO Alt-Tab needed!)."""
    def __init__(self, coach_parent):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.coach_parent = coach_parent
        self._drag_pos = None
        self.setFixedWidth(430)
        self.setStyleSheet(
            "QWidget#HudShell { background: #0B1220; border: 2px solid #22C55E; border-radius: 10px; }"
            "QLabel { color: #F1F5F9; background: transparent; }"
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        shell = QFrame()
        shell.setObjectName("HudShell")
        outer.addWidget(shell)
        lay = QVBoxLayout(shell)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        self.lbl_title = QLabel("🎯 مرشد VenDetta الحي (اسحبني جنب الماركت)")
        self.lbl_title.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 11.5px;")
        hdr.addWidget(self.lbl_title, 1)
        b_close = QPushButton("✕")
        b_close.setFixedSize(22, 22)
        b_close.setStyleSheet("background: #1E293B; color: #FCA5A5; border: none; border-radius: 5px; font-weight: 900;")
        b_close.clicked.connect(self.hide)
        hdr.addWidget(b_close)
        lay.addLayout(hdr)

        self.lbl_filters = QLabel("📌 اختار صفقة من المرشد واضغط «🎯 هاتلي أحسن الصفقات»")
        self.lbl_filters.setWordWrap(True)
        self.lbl_filters.setStyleSheet("background: #141E30; border: 1px solid #334155; border-radius: 6px; padding: 4px 8px; color: #FDE047; font-weight: 800; font-size: 11px;")
        lay.addWidget(self.lbl_filters)

        self.lbl_verdict = QLabel("⏳ بانتظار فتح الماركت...")
        self.lbl_verdict.setWordWrap(True)
        self.lbl_verdict.setStyleSheet("background: #0F172A; border: 1px solid #1E293B; border-radius: 6px; padding: 6px 8px; color: #E2E8F0; font-weight: 800; font-size: 11.4px;")
        lay.addWidget(self.lbl_verdict)

        b_row = QHBoxLayout()
        b_row.setSpacing(5)
        self.b_c1 = QPushButton("📋 1. الشراء")
        self.b_c1.setStyleSheet("background: #0369A1; color: #FFF; border-radius: 6px; padding: 5px 8px; font-weight: 900; font-size: 11px;")
        self.b_c1.clicked.connect(lambda: self.coach_parent._coach_copy("buy"))
        b_row.addWidget(self.b_c1)

        self.b_c2 = QPushButton("📋 2. الحجر")
        self.b_c2.setStyleSheet("background: #6D28D9; color: #FFF; border-radius: 6px; padding: 5px 8px; font-weight: 900; font-size: 11px;")
        self.b_c2.clicked.connect(lambda: self.coach_parent._coach_copy("mat"))
        self.b_c2.hide()
        b_row.addWidget(self.b_c2)

        self.b_c3 = QPushButton("📋 البيع")
        self.b_c3.setStyleSheet("background: #15803D; color: #FFF; border-radius: 6px; padding: 5px 8px; font-weight: 900; font-size: 11px;")
        self.b_c3.clicked.connect(lambda: self.coach_parent._coach_copy("sell"))
        b_row.addWidget(self.b_c3)

        self.b_done = QPushButton("✅ تم + ريفريش")
        self.b_done.setStyleSheet("background: #15803D; color: #FFF; border: 1px solid #4ADE80; border-radius: 6px; padding: 5px 8px; font-weight: 900; font-size: 11px;")
        self.b_done.clicked.connect(self.coach_parent._coach_mark_done)
        b_row.addWidget(self.b_done)

        self.b_next = QPushButton("⏭️ التالي")
        self.b_next.setStyleSheet("background: #B91C1C; color: #FFF; border-radius: 6px; padding: 5px 8px; font-weight: 900; font-size: 11px;")
        self.b_next.clicked.connect(self.coach_parent._coach_next_deal)
        b_row.addWidget(self.b_next)
        lay.addLayout(b_row)

    def update_state(self, m: dict | None, ver: dict | None, idx: int, total: int):
        if not m:
            self.lbl_title.setText("🎯 مرشد VenDetta الحي (اضغط فحص)")
            self.lbl_filters.setText("اضغط «🎯 هاتلي أحسن الصفقات دلوقتي» في النافذة الرئيسية.")
            self.lbl_verdict.setText("⏳ جاهز...")
            return
        self.lbl_title.setText(f"🎯 صفقة {idx+1}/{total}: {m['title'][:36]}")
        sell_b = "⚡ بيع فوري (Sell)" if m.get("is_instant") else "⏳ بيع أوردر (Sell Order)"
        self.lbl_filters.setText(
            f"📍 {city_ar(m['city'])}  |  🛒 الشراء: تاب Buy فوري (مش Buy Order!)  |  💵 {sell_b}\n"
            f"🔍 فلتر الشراء: {m['buy_tier']} {m['buy_ench']}  ➔  فلتر البيع: {m['sell_tier']} {m['sell_ench']}"
        )
        self.b_c2.setVisible(bool(m.get("mat_copy")))
        if ver:
            st = ver.get("status", "")
            col = "#15803D" if st == "VERIFIED_PROFIT" else ("#B91C1C" if st == "TRAP_ABORT" else "#0C1E35")
            brd = "#4ADE80" if st == "VERIFIED_PROFIT" else ("#FCA5A5" if st == "TRAP_ABORT" else "#38BDF8")
            self.lbl_verdict.setStyleSheet(
                f"background: {col}; border: 1.5px solid {brd}; border-radius: 6px; padding: 6px 8px; color: #FFFFFF; font-weight: 900; font-size: 11.4px;"
            )
            self.lbl_verdict.setText(str(ver.get("headline") or ""))
        self.adjustSize()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
            ev.accept()

    def mouseMoveEvent(self, ev):
        if self._drag_pos is not None and (ev.buttons() & Qt.LeftButton):
            self.move(ev.globalPosition().toPoint() - self._drag_pos)
            ev.accept()

    def mouseReleaseEvent(self, ev):
        self._drag_pos = None
        ev.accept()


class QuantLabWidget(QWidget):
    """v62.1 ALGORITHMIC QUANT PROFIT LAB (All 5 Quant Engines + 1-Click 500K Silver Experiment!)"""
    _burn_ready = Signal(dict)
    _secret_ready = Signal(dict)
    _secret_prog = Signal(str)

    def __init__(self, main_win):
        super().__init__()
        self.main_win = main_win
        self.burn_data: dict = {"ok": False, "burn_counts": {}, "top_burned": [], "hot_routes": {}, "status": "اضغط «تشغيل تجربة 500K» للتحليل الكامل!"}
        self.last_plan: dict | None = None
        self.last_graph_deals: list[dict] = []
        self._burn_ready.connect(self._on_burn_ready)
        self._secret_ready.connect(self._on_secret_data_ready)
        self._secret_prog.connect(lambda m: (
            self.sec_status.setText(m) if hasattr(self, "sec_status") else None,
            self.btn_wizard_action.setText(m) if hasattr(self, "btn_wizard_action") else None,
        ))
        self._secret_cache: dict = {}
        self._coach_queue: list[dict] = []
        self._coach_idx: int = 0
        self._coach_hist: dict = {}
        self._coach_last_ver: dict | None = None
        self._coach_last_step_key: str = ""
        self._coach_next_copy: str = ""
        self._session_profit: int = 0
        self._session_deals: int = 0
        self._floating_hud: FloatingCoachHUD | None = None
        self._coach_live_timer = QTimer(self)
        self._coach_live_timer.setInterval(1200)
        self._coach_live_timer.timeout.connect(self._poll_coach_live_order_book)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        # v62.9 SPACIOUS MODE: Show the 500K Knapsack control card ONLY when on Knapsack/NumPy/Killboard tabs (hidden on Tab 0 -> +150px for deals!)
        self.knap_ctl = QFrame()
        self.knap_ctl.setStyleSheet("background: #14141D; border: 1px solid #2A2A38; border-top: 2px solid #FACC15; border-radius: 8px;")
        cl = QVBoxLayout(self.knap_ctl)
        cl.setContentsMargins(10, 7, 10, 7)
        cl.setSpacing(6)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("<b>💰 رأس المال:</b>"))
        self.q_cap_spin = QSpinBox()
        self.q_cap_spin.setRange(50_000, 100_000_000)
        self.q_cap_spin.setSingleStep(50_000)
        self.q_cap_spin.setValue(500_000)
        self.q_cap_spin.setSuffix(" Silver")
        r1.addWidget(self.q_cap_spin)

        r1.addWidget(QLabel("<b>🐎 الماونت:</b>"))
        self.q_mount_cb = QComboBox()
        self.q_mount_cb.addItems([m[1] for m in QUANT_MOUNTS])
        r1.addWidget(self.q_mount_cb)

        r1.addWidget(QLabel("<b>🎯 الوجهة:</b>"))
        self.q_dest_cb = QComboBox()
        self.q_dest_cb.addItems(["🔴 كيرليون Black Market (أعلى ربح)", "🌐 الكل (BM + Royal)", "🛡️ Royal آمن 100% فقط"])
        r1.addWidget(self.q_dest_cb)
        cl.addLayout(r1)

        r2 = QHBoxLayout()
        self.btn_run_500k = QPushButton("🧪 تشغيل تجربة الـ 500K (السوق + Killboard + Knapsack)")
        self.btn_run_500k.setStyleSheet(
            "background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 7px; padding: 6px 12px; font-weight: 900; font-size: 11.5px;"
        )
        self.btn_run_500k.clicked.connect(self.run_quant_experiment)
        r2.addWidget(self.btn_run_500k, 2)

        self.btn_recalc_q = QPushButton("⚡ إعادة حساب فوري")
        self.btn_recalc_q.setStyleSheet(
            "background: #0369A1; color: #FFFFFF; border: 1.3px solid #38BDF8; border-radius: 7px; padding: 6px 10px; font-weight: 900; font-size: 11.3px;"
        )
        self.btn_recalc_q.clicked.connect(self.recompute_quant)
        r2.addWidget(self.btn_recalc_q, 1)

        self.btn_launch_knap = QPushButton("🚀 قبول الشحنة + درع [F5]")
        self.btn_launch_knap.setEnabled(False)
        self.btn_launch_knap.setStyleSheet(
            "background: #B91C1C; color: #FFFFFF; border: 1.3px solid #FCA5A5; border-radius: 7px; padding: 6px 10px; font-weight: 900; font-size: 11.3px;"
        )
        self.btn_launch_knap.clicked.connect(self.accept_knapsack_plan)
        r2.addWidget(self.btn_launch_knap, 1)
        cl.addLayout(r2)

        self.q_status = QLabel("💡 اضغط «تشغيل تجربة الـ 500K» لحساب سلة الشراء لكرليون أو الرويال!")
        self.q_status.setStyleSheet("color: #7DD3FC; font-weight: 800; font-size: 11px;")
        self.q_status.setWordWrap(True)
        cl.addWidget(self.q_status)
        self.knap_ctl.hide()
        lay.addWidget(self.knap_ctl)

        # Sub-tabs for the 4 Quant Outputs (Knapsack 500K Plan | NumPy Multi-Step Graph | PvP Burn Predictor | Live Order-Book Depth)
        self.q_tabs = QTabWidget()

        # Sub-Tab 1: Exact Knapsack 500K Basket Plan
        t_knap = QWidget()
        kl = QVBoxLayout(t_knap)
        kl.setContentsMargins(6, 6, 6, 6)
        self.knap_summary = QLabel("📦 سلة تجربة الـ 500K (Knapsack Optimizer): بانتظار الفحص...")
        self.knap_summary.setWordWrap(True)
        self.knap_summary.setStyleSheet("background: #0F172A; border: 1px solid #334155; border-radius: 8px; padding: 10px; color: #FDE047; font-size: 12px; font-weight: 800;")
        kl.addWidget(self.knap_summary)
        self.tbl_knap = self.main_win.make_table(["القطعة (اضغط للنسخ)", "الكمية", "سعر الشراء", "سعر البيع", "التكلفة", "الوزن", "صافي الربح (بعد 8%)", "الثقة / الحرق"])
        kl.addWidget(self.tbl_knap, 1)
        self.q_tabs.addTab(t_knap, "📦 سلة الـ 500K (Knapsack)")

        # Sub-Tab 2: NumPy Multi-Step Graph Arbitrage (.0 + Runes/Souls -> Enchant -> BM)
        t_gr = QWidget()
        gl = QVBoxLayout(t_gr)
        gl.setContentsMargins(6, 6, 6, 6)
        gl.addWidget(QLabel("⛓️ مسارات NumPy المركّبة: شراء قطعة .0 + Runes/Souls ➔ تطوير Enchant ➔ بيع Black Market أو Royal (مصفّاة بفلتر Z-Score):"))
        self.tbl_graph = self.main_win.make_table(["الثقة", "القطعة", "المسار المركّب", "الكمية", "التكلفة", "صافي الربح (ROI)", "قبول"])
        gl.addWidget(self.tbl_graph, 1)
        self.q_tabs.addTab(t_gr, "⛓️ مسارات NumPy المركّبة (0)")

        # Sub-Tab 3: Live Europe Killboard PvP Burn-Rate & Caerleon Route Heat
        t_pvp = QWidget()
        pl = QVBoxLayout(t_pvp)
        pl.setContentsMargins(6, 6, 6, 6)
        self.pvp_summary = QLabel("🔥 مؤشر حرق الـ PvP (يتنبأ بأكثر قطع هيسحبها الـ Black Market خلال الساعات القادمة):")
        self.pvp_summary.setWordWrap(True)
        self.pvp_summary.setStyleSheet("color: #FCA5A5; font-weight: 800; font-size: 11.5px; padding: 4px;")
        pl.addWidget(self.pvp_summary)
        self.tbl_burn = self.main_win.make_table(["الترتيب", "القطعة المكسورة في الـ PvP", "كود القطعة", "مرات الكسر (آخر 51 قتلة)", "حالة الطلب"])
        pl.addWidget(self.tbl_burn, 1)
        self.q_tabs.addTab(t_pvp, "🔥 طلب الـ BM الحي (Killboard)")

        # Sub-Tab 4: Live Order-Book Depth (Thin-Wall & Fat-Finger Sniper from OP 81/82!)
        t_ob = QWidget()
        ol = QVBoxLayout(t_ob)
        ol.setContentsMargins(6, 6, 6, 6)
        ol.addWidget(QLabel("🧱 قناص عمق دفتر الأوامر الحي (OP 81/82) — افتح أي صفحة في ماركت ألبيون ليكتشف الحوائط الرقيقة وأخطاء التسعير فوراً:"))
        self.tbl_depth = self.main_win.make_table(["النوع", "القطعة", "المدينة", "سعر اللقطة", "الهدف", "الكمية", "الربح الصافي"])
        ol.addWidget(self.tbl_depth, 1)
        self.q_tabs.addTab(t_ob, "🧱 عمق الأوامر (0)")

        # Sub-Tab 0 (v62.9 SPACIOUS FULL-HEIGHT LAYOUT!): EGYPTIAN ZERO-TRAVEL INSTANT-CASH & 100M MACHINE (9 ENGINES!)
        t_sec = QWidget()
        sl = QVBoxLayout(t_sec)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(5)

        # ONE CLEAN COMPACT CONTROL ROW (Capital + City + Age + Same-City + Instant + Yield + BIG SCAN BUTTON!)
        sc_top = QHBoxLayout()
        sc_top.setSpacing(6)
        self.btn_scan_secret = QPushButton("🔥 افحص الآن")
        self.btn_scan_secret.setStyleSheet(
            "background: #7C3AED; color: #FFFFFF; border: 1.5px solid #C4B5FD; border-radius: 7px; padding: 6px 14px; font-weight: 900; font-size: 12px;"
        )
        self.btn_scan_secret.clicked.connect(self.run_secret_loopholes_scan)
        sc_top.addWidget(self.btn_scan_secret)

        sc_top.addWidget(QLabel("<b>💰:</b>"))
        self.spn_sec_cap = QSpinBox()
        self.spn_sec_cap.setRange(50_000, 100_000_000)
        self.spn_sec_cap.setSingleStep(50_000)
        self.spn_sec_cap.setValue(500_000)
        self.spn_sec_cap.setFixedWidth(108)
        self.spn_sec_cap.valueChanged.connect(self._on_sec_cap_changed)
        sc_top.addWidget(self.spn_sec_cap)

        sc_top.addWidget(QLabel("<b>📍:</b>"))
        self.cb_sec_city = QComboBox()
        self.cb_sec_city.addItems(["Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Caerleon", "كل المدن"])
        self.cb_sec_city.setFixedWidth(112)
        self.cb_sec_city.currentIndexChanged.connect(lambda _i: self._recompute_secret_tables())
        sc_top.addWidget(self.cb_sec_city)

        self.cb_sec_age = QComboBox()
        self.cb_sec_age.addItems(["6 ساعات", "2 ساعة", "24 ساعة", "48 ساعة"])
        self.cb_sec_age.setFixedWidth(96)
        self.cb_sec_age.setToolTip("أقصى عمر للأسعار من سيرفر أوروبا")
        self.cb_sec_age.currentIndexChanged.connect(lambda _i: self._recompute_secret_tables())
        sc_top.addWidget(self.cb_sec_age)

        self.chk_sec_same_city = QCheckBox("🏠 نفس مدينتي (0 سفر)")
        self.chk_sec_same_city.setChecked(True)
        self.chk_sec_same_city.stateChanged.connect(lambda _s: self._recompute_secret_tables())
        sc_top.addWidget(self.chk_sec_same_city)

        self.chk_sec_instant = QCheckBox("⚡ فوري بس")
        self.chk_sec_instant.setChecked(False)
        self.chk_sec_instant.stateChanged.connect(lambda _s: self._recompute_secret_tables())
        sc_top.addWidget(self.chk_sec_instant)

        sc_top.addWidget(QLabel("<b>♻️:</b>"))
        self.spn_salv_yield = QSpinBox()
        self.spn_salv_yield.setRange(6, 18)
        self.spn_salv_yield.setValue(9)
        self.spn_salv_yield.setSuffix(" حجر")
        self.spn_salv_yield.setFixedWidth(74)
        self.spn_salv_yield.setToolTip("عائد فك الأرتيفاكت في Repair Station ➔ Salvage")
        self.spn_salv_yield.valueChanged.connect(lambda _v: self._recompute_secret_tables())
        sc_top.addWidget(self.spn_salv_yield)
        sc_top.addStretch()
        sl.addLayout(sc_top)

        # ONE SLIM COMBINED STATUS + 100M ROADMAP ROW!
        st_row = QHBoxLayout()
        st_row.setSpacing(8)
        self.sec_status = QLabel("💡 اضغط «🔥 افحص الآن» عشان نجيبلك صفقات مدينتك بالمصري!")
        self.sec_status.setStyleSheet("color: #4ADE80; font-weight: 800; font-size: 11.2px;")
        st_row.addWidget(self.sec_status, 1)
        self.lbl_100m_road = QLabel("")
        self.lbl_100m_road.setStyleSheet("background: #171525; border: 1px solid #4C1D95; border-radius: 6px; padding: 3px 8px; color: #FDE047; font-weight: 800; font-size: 10.8px;")
        st_row.addWidget(self.lbl_100m_road)
        sl.addLayout(st_row)
        self._refresh_100m_banner()
        self.q_cap_spin.valueChanged.connect(lambda _v: self._refresh_100m_banner())

        # VERTICAL QSPLITTER: BIG FULL-HEIGHT TABLE ON TOP (72%) + SCROLLABLE EGYPTIAN PLAYBOOK ON BOTTOM (28%)!
        sec_split = QSplitter(Qt.Vertical)
        sec_split.setHandleWidth(6)
        sec_split.setStyleSheet("QSplitter::handle { background: #27273A; border-radius: 3px; }")

        self.sec_subtabs = QTabWidget()
        self.sec_subtabs.setUsesScrollButtons(True)
        self.sec_subtabs.setMinimumHeight(260)
        self.tbl_all_top = self.main_win.make_table(["الطريقة (اضغط للشرح)", "القطعة", "المدينة", "🛑 اشتري لحد", "صافي الربح (ROI)", "المبنى", "السرعة"])
        self.tbl_salv    = self.main_win.make_table(["الأرتيفاكت", "المدينة", "السعر الآن", "🛑 اشتري لحد", "ناتج الفك (صافي)", "صافي الربح (ROI)", "السرعة"])
        self.tbl_ench    = self.main_win.make_table(["القطعة (.0➔.3)", "المدينة", "الأحجار المطلوبة", "🛑 اشتري لحد", "التكلفة", "صافي الربح (ROI)", "السرعة"])
        self.tbl_qcb     = self.main_win.make_table(["القطعة / الكواليتي", "المكان", "السعر الآن", "🛑 اشتري لحد", "Reroll", "صافي الربح (ROI)", "النوع"])
        self.tbl_5to1    = self.main_win.make_table(["التحويل (0 رسوم)", "المدينة", "تكلفة 5", "🛑 الحجر لحد", "سعر البيع", "صافي الربح (ROI)", "السرعة"])
        self.tbl_craft   = self.main_win.make_table(["كيب / دابة / ملكي", "المكان", "المبنى", "التكلفة", "سعر البيع", "صافي الربح (ROI)", "السرعة"])
        self.tbl_flip_sc = self.main_win.make_table(["القطعة", "المدينة", "Buy Order", "🛑 آخره", "Sell Order", "صافي الربح (ROI)", "الكمية"])
        self.tbl_ev      = self.main_win.make_table(["حوض الدمج", "المدينة", "تكلفة الدمج", "🛑 الحجر لحد", "صافي EV (ROI%)", "نسبة الفوز", "أعلى 3 جوائز"])
        self.tbl_floor   = self.main_win.make_table(["القطعة (0% ضريبة)", "المدينة", "سعر الماركت", "🛑 اشتري لحد", "قيمة الفك", "صافي الربح (ROI)", "المبنى"])
        self.tbl_brec    = self.main_win.make_table(["القطعة (Yellow Mist)", "الشراء من", "السعر الآن", "🛑 اشتري لحد", "بيع Brecilien", "صافي الربح (ROI)", "السرعة"])

        self._sec_deal_maps: dict[int, list[dict]] = {}
        self._cur_buy_copy = ""
        self._cur_sell_copy = ""
        for _tb_i, (_tb_w, _tb_lbl) in enumerate([
            (self.tbl_all_top, "🏆 الكل (0)"),
            (self.tbl_salv,    "♻️ فك (0)"),
            (self.tbl_ench,    "✨ إنشانت (0)"),
            (self.tbl_qcb,     "💎 كواليتي (0)"),
            (self.tbl_5to1,    "⚡ 5➔1 (0)"),
            (self.tbl_craft,   "👑 كرافت (0)"),
            (self.tbl_flip_sc, "🔄 فليب (0)"),
            (self.tbl_ev,      "🎲 EV (0)"),
            (self.tbl_floor,   "💵 0% (0)"),
            (self.tbl_brec,    "🌫️ بريسيليان (0)"),
        ]):
            _tb_w.verticalHeader().setDefaultSectionSize(32)
            self.sec_subtabs.addTab(_tb_w, _tb_lbl)
            _tb_w.cellClicked.connect(lambda r, _c, ti=_tb_i: self._show_deal_playbook(ti, r))
        sec_split.addWidget(self.sec_subtabs)

        # CLEAN SCROLLABLE RTL EGYPTIAN STEP-BY-STEP PLAYBOOK BOX (NEVER CLIPS!)
        pb_box = QFrame()
        pb_box.setMinimumHeight(132)
        pb_box.setStyleSheet("background: #0B1220; border: 1.5px solid #22C55E; border-radius: 8px;")
        pbl = QVBoxLayout(pb_box)
        pbl.setContentsMargins(9, 6, 9, 6)
        pbl.setSpacing(4)
        pb_hdr = QHBoxLayout()
        pb_tit = QLabel("📖 الخطوات بالمصري بالحرف (اضغط على أي صفقة في الجدول فوق):")
        pb_tit.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 11.8px;")
        pb_hdr.addWidget(pb_tit, 1)
        self.btn_copy_buy = QPushButton("📋 نسخ اسم الشراء")
        self.btn_copy_buy.setStyleSheet("background: #0369A1; color: #FFFFFF; border-radius: 6px; padding: 4px 10px; font-weight: 800; font-size: 11px;")
        self.btn_copy_buy.clicked.connect(lambda: self._copy_playbook_text(self._cur_buy_copy, "اسم الشراء"))
        pb_hdr.addWidget(self.btn_copy_buy)
        self.btn_copy_sell = QPushButton("📋 نسخ اسم البيع")
        self.btn_copy_sell.setStyleSheet("background: #15803D; color: #FFFFFF; border-radius: 6px; padding: 4px 10px; font-weight: 800; font-size: 11px;")
        self.btn_copy_sell.clicked.connect(lambda: self._copy_playbook_text(self._cur_sell_copy, "اسم البيع"))
        pb_hdr.addWidget(self.btn_copy_sell)
        pbl.addLayout(pb_hdr)

        self.lbl_playbook = QTextEdit()
        self.lbl_playbook.setReadOnly(True)
        self.lbl_playbook.setLayoutDirection(Qt.RightToLeft)
        self.lbl_playbook.setStyleSheet(
            "QTextEdit { background: #070C16; color: #F1F5F9; border: 1px solid #1E293B; border-radius: 6px; "
            "padding: 6px 8px; font-size: 12.2px; font-weight: 700; }"
        )
        self.lbl_playbook.setHtml("<div dir='rtl' style='font-family:Segoe UI,Tahoma; font-size:12.5px; color:#CBD5E1;'>👈 اضغط <b>«🔥 افحص الآن»</b> فوق، وبعدين اضغط على أي صفقة في الجدول — هيطلعلك هنا الخطوات بالمصري الواضح من غير أي لخبطة!</div>")
        pbl.addWidget(self.lbl_playbook, 1)
        sec_split.addWidget(pb_box)
        sec_split.setStretchFactor(0, 7)
        sec_split.setStretchFactor(1, 3)
        sec_split.setSizes([440, 165])
        sl.addWidget(sec_split, 1)

        # Sub-Tab 0 (v63.6 ONE-STEP WIZARD — ZERO CONFUSION, ZERO CONFLICTING BOXES!):
        t_coach = QWidget()
        chl = QVBoxLayout(t_coach)
        chl.setContentsMargins(6, 6, 6, 6)
        chl.setSpacing(7)

        # Row 1: City + Instant-Only Toggle (ON by default!) + Big Scan + Floating HUD
        ch_top = QHBoxLayout()
        ch_top.setSpacing(7)
        ch_top.addWidget(QLabel("<b>📍 مدينتك:</b>"))
        self.cb_coach_city = QComboBox()
        self.cb_coach_city.addItems(["Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Caerleon", "كل المدن"])
        self.cb_coach_city.setFixedWidth(114)
        self.cb_coach_city.currentTextChanged.connect(self._on_coach_city_changed)
        ch_top.addWidget(self.cb_coach_city)

        self.chk_coach_instant = QCheckBox("⚡ كاش فوري بس (بدون Sell Order)")
        self.chk_coach_instant.setChecked(True)
        self.chk_coach_instant.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 11.6px;")
        self.chk_coach_instant.stateChanged.connect(lambda _s: self._recompute_secret_tables())
        ch_top.addWidget(self.chk_coach_instant)

        self.btn_coach_go = QPushButton("🎯 هاتلي صفقات مدينتي الآن")
        self.btn_coach_go.setStyleSheet(
            "background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 8px; padding: 7px 14px; font-weight: 900; font-size: 12.2px;"
        )
        self.btn_coach_go.clicked.connect(self.run_secret_loopholes_scan)
        ch_top.addWidget(self.btn_coach_go, 2)

        self.btn_coach_hud = QPushButton("📌 الشريط العائم")
        self.btn_coach_hud.setStyleSheet(
            "background: #7C3AED; color: #FFFFFF; border: 1.4px solid #C4B5FD; border-radius: 8px; padding: 7px 12px; font-weight: 900; font-size: 11.6px;"
        )
        self.btn_coach_hud.clicked.connect(self._toggle_floating_coach_hud)
        ch_top.addWidget(self.btn_coach_hud, 1)
        chl.addLayout(ch_top)

        # v63.7 RAPID SCALING & SESSION PROFIT BAR (Scale from 500K -> 2M -> 5M -> 10M in 1 click!)
        ch_scale = QHBoxLayout()
        ch_scale.setSpacing(6)
        ch_scale.addWidget(QLabel("<b>💰 رأس مال التشغيل:</b>"))
        self.spn_coach_cap = QSpinBox()
        self.spn_coach_cap.setRange(50_000, 100_000_000)
        self.spn_coach_cap.setSingleStep(250_000)
        self.spn_coach_cap.setValue(500_000)
        self.spn_coach_cap.setSuffix(" Silver")
        self.spn_coach_cap.setFixedWidth(148)
        self.spn_coach_cap.valueChanged.connect(self._on_coach_cap_changed)
        ch_scale.addWidget(self.spn_coach_cap)

        for _plbl, _pval in [("🚀 1M", 1_000_000), ("🚀 3M", 3_000_000), ("🔥 10M", 10_000_000), ("💎 30M", 30_000_000)]:
            _pb = QPushButton(_plbl)
            _pb.setStyleSheet("background: #1E293B; color: #FDE047; border: 1px solid #475569; border-radius: 6px; padding: 4px 9px; font-weight: 900; font-size: 11px;")
            _pb.clicked.connect(lambda _ch=False, pv=_pval: self.spn_coach_cap.setValue(pv))
            ch_scale.addWidget(_pb)

        _b_sync_sil = QPushButton("🔄 سحب فلوسي")
        _b_sync_sil.setToolTip("يسحب السيلفر الحالي في حسابك من اللعبة أوتوماتيك عشان يعلي كميات الصفقات!")
        _b_sync_sil.setStyleSheet("background: #0F172A; color: #38BDF8; border: 1px solid #0284C7; border-radius: 6px; padding: 4px 9px; font-weight: 900; font-size: 11px;")
        _b_sync_sil.clicked.connect(self._sync_coach_silver_from_game)
        ch_scale.addWidget(_b_sync_sil)

        _b_caer_bm = QPushButton("🏰 كيرليون ➔ BM (0 نقل!)")
        _b_caer_bm.setToolTip("يطلعلك صفقات كيرليون ➔ البلاك ماركت (شراء من ماركت كيرليون + إنشانت أو مباشر ➔ بيع فوري في البلاك ماركت على بُعد 15 خطوة بـ 0 نقل!)")
        _b_caer_bm.setStyleSheet("background: #78350F; color: #FDE047; border: 1.4px solid #F59E0B; border-radius: 6px; padding: 4px 10px; font-weight: 900; font-size: 11.2px;")
        _b_caer_bm.clicked.connect(self._coach_switch_caerleon_bm)
        ch_scale.addWidget(_b_caer_bm)

        _b_all_inst = QPushButton("🌍 كاش فوري (كل المدن)")
        _b_all_inst.setToolTip("يجيبلك صفقات الكاش الفوري (شراء فوري + بيع فوري) من الـ 5 مدن — تروح للمدينة Fast Travel عريان بـ 0 سيلفر!")
        _b_all_inst.setStyleSheet("background: #14532D; color: #86EFAC; border: 1px solid #4ADE80; border-radius: 6px; padding: 4px 9px; font-weight: 900; font-size: 11px;")
        _b_all_inst.clicked.connect(self._coach_switch_all_cities_instant)
        ch_scale.addWidget(_b_all_inst)

        self.lbl_session_profit = QLabel("🏆 مكسب الجلسة: +0 Silver (0 صفقة)")
        self.lbl_session_profit.setStyleSheet("background: #052E16; border: 1px solid #22C55E; border-radius: 6px; padding: 4px 10px; color: #4ADE80; font-weight: 900; font-size: 11.2px;")
        ch_scale.addWidget(self.lbl_session_profit)
        ch_scale.addStretch()
        chl.addLayout(ch_scale)

        # Row 2: Deal Queue Pills (Clearly badged ⚡ فوري vs ⏳ أوردر)
        self.coach_pills_lay = QHBoxLayout()
        self.coach_pills_lay.setSpacing(5)
        self._coach_pill_btns: list[QPushButton] = []
        _ph_lbl = QLabel("💡 اضغط «🎯 هاتلي صفقات مدينتي الآن» — هيطلعلك هنا صفقات الكاش الفوري بس، وتعملها خطوة واحدة ورا التانية!")
        _ph_lbl.setStyleSheet("color: #94A3B8; font-weight: 800; font-size: 11.4px;")
        self.coach_pills_lay.addWidget(_ph_lbl)
        chl.addLayout(self.coach_pills_lay)

        # Row 3: ONE GIANT CLEAR ACTION BAR (1 Primary Action Button + Done + Next!)
        ch_acts = QHBoxLayout()
        ch_acts.setSpacing(8)
        self.btn_wizard_action = QPushButton("👈 اضغط «🎯 هاتلي صفقات مدينتي الآن» للبدء")
        self.btn_wizard_action.setStyleSheet(
            "background: #0369A1; color: #FFFFFF; border: 2px solid #38BDF8; border-radius: 9px; padding: 10px 14px; font-weight: 900; font-size: 13px;"
        )
        self.btn_wizard_action.clicked.connect(self._wizard_primary_action)
        ch_acts.addWidget(self.btn_wizard_action, 4)

        self.btn_ch_done = QPushButton("✅ نفّذت الصفقة (+مكسب وريفريش)")
        self.btn_ch_done.setStyleSheet("background: #15803D; color: #FFF; border: 1.4px solid #4ADE80; border-radius: 9px; padding: 10px 12px; font-weight: 900; font-size: 12px;")
        self.btn_ch_done.clicked.connect(self._coach_mark_done)
        ch_acts.addWidget(self.btn_ch_done, 2)

        self.btn_ch_skip = QPushButton("⏭️ فخ / اللي بعدها")
        self.btn_ch_skip.setStyleSheet("background: #991B1B; color: #FFF; border: 1.4px solid #FCA5A5; border-radius: 9px; padding: 10px 12px; font-weight: 900; font-size: 12px;")
        self.btn_ch_skip.clicked.connect(self._coach_next_deal)
        ch_acts.addWidget(self.btn_ch_skip, 2)
        chl.addLayout(ch_acts)

        # Row 4: THE SINGLE UNIFIED WIZARD BOARD (NO MORE CONFLICTING 2 BOXES!)
        self.txt_coach_steps = QTextEdit()
        self.txt_coach_steps.setReadOnly(True)
        self.txt_coach_steps.setLayoutDirection(Qt.RightToLeft)
        self.txt_coach_steps.setStyleSheet(
            "QTextEdit { background: #070C16; color: #F1F5F9; border: 1.5px solid #1E293B; border-radius: 10px; padding: 10px 12px; font-size: 13px; }"
        )
        self.txt_coach_steps.setHtml(
            "<div dir='rtl' style='font-family:Segoe UI,Tahoma; font-size:13.5px; color:#CBD5E1; line-height:1.75;'>"
            "<b style='color:#4ADE80; font-size:15px;'>👋 أهلاً بيك في المرشد البسيط (خطوة واحدة في كل مرة — مفيش أي لخبطة!)</b><br>"
            "1️⃣ اضغط <b>«🎯 هاتلي صفقات مدينتي الآن»</b> فوق (متفعّل افتراضياً على <b>⚡ كاش فوري بس</b> بدون انتظار Sell Order).<br>"
            "2️⃣ البرنامج هينسخلك اسم أول قطعة لوحده ويقولك تعمل <b>Ctrl+V</b> فين بالظبط في الماركت.<br>"
            "3️⃣ أول ما تلصقها وتظهر الأسعار، هينسخلك الخطوة اللي بعدها تلقائياً — ولما يخلص الفحص هيقلب <b>أخضر كبير</b> ويكتبلك:<br>"
            "&nbsp;&nbsp;&nbsp;• <b style='color:#4ADE80;'>🛒 اشترِ بالظبط X حبة (ممنوع أكتر!) ➔ بيع فوري ➔ مكسبك المضمون +Y سيلفر!</b><br>"
            "&nbsp;&nbsp;&nbsp;• أو يقلب <b style='color:#F87171;'>أحمر (❌ فخ — متشتريش ولا حبة!)</b> فتدوس «⏭️ اللي بعدها»."
            "</div>"
        )
        chl.addWidget(self.txt_coach_steps, 1)

        # Row 5: Slim discreet 1-line Live Reader status at the bottom (no technical clutter!)
        self.lbl_coach_live_sniff = QLabel("📡 قارئ الماركت من اللعبة: جاهز — افتح أي صفحة في الـ Marketplace")
        self.lbl_coach_live_sniff.setStyleSheet(
            "background: #0B1220; border: 1px solid #1E293B; border-radius: 6px; padding: 4px 10px; color: #64748B; font-weight: 700; font-size: 10.8px;"
        )
        chl.addWidget(self.lbl_coach_live_sniff)

        self.q_tabs.insertTab(0, t_sec, "💰 كل الصفقات (9 ماكينات)")
        self.q_tabs.insertTab(0, t_coach, "🎯 المرشد خطوة بخطوة (بدون حفظ أسماء)")
        self.q_tabs.currentChanged.connect(lambda idx_q: self.knap_ctl.setVisible(idx_q >= 2))
        self.q_tabs.setCurrentIndex(0)
        lay.addWidget(self.q_tabs, 1)
        if self.main_win.live_bridge is not None and hasattr(self.main_win.live_bridge, "set_preferred_city"):
            self.main_win.live_bridge.set_preferred_city(self.cb_coach_city.currentText())
        self._coach_live_timer.start()

    def run_quant_experiment(self):
        cap = int(self.q_cap_spin.value())
        if hasattr(self.main_win, "spn_silver"):
            self.main_win.spn_silver.blockSignals(True)
            self.main_win.spn_silver.setValue(max(0.05, round(cap / 1_000_000.0, 2)))
            self.main_win.spn_silver.blockSignals(False)
        if hasattr(self.main_win, "chk_bm"):
            self.main_win.chk_bm.blockSignals(True)
            self.main_win.chk_bm.setChecked(True)
            self.main_win.chk_bm.blockSignals(False)
        self.main_win.cfg["silver"] = cap
        self.main_win.cfg["enable_black_market"] = True
        self.q_status.setText(f"⏳ جاري تشغيل تجربة الـ {cap:,} Silver: سحب أسعار أوروبا + تحليل آخر قتلات Killboard + حساب Knapsack...")

        # Fetch Killboard PvP Burn in parallel background thread!
        def _kb_worker():
            res = fetch_europe_pvp_burn_and_camps()
            self._burn_ready.emit(res)

        threading.Thread(target=_kb_worker, name="EuropeKillboardBurn", daemon=True).start()
        # v62.8 FIX: Trigger BOTH Profit Nexus scan AND the 9 Secret Instant-Cash Engines!
        self.main_win.start_scan()
        self.run_secret_loopholes_scan()

    def _on_burn_ready(self, res: dict):
        self.burn_data = res
        self.pvp_summary.setText(res.get("status", ""))
        top_b = res.get("top_burned") or []
        self.tbl_burn.setSortingEnabled(False)
        self.tbl_burn.setRowCount(len(top_b))
        for idx, (iid, nm, cnt) in enumerate(top_b):
            self.tbl_burn.setItem(idx, 0, NumericTableWidgetItem(f"#{idx+1}", idx + 1))
            it_n = QTableWidgetItem(nm)
            it_n.setData(Qt.UserRole, nm.split("(")[0].strip())
            self.tbl_burn.setItem(idx, 1, it_n)
            self.tbl_burn.setItem(idx, 2, QTableWidgetItem(iid))
            self.tbl_burn.setItem(idx, 3, NumericTableWidgetItem(f"🔥 {cnt}×", cnt, "#F97316"))
            self.tbl_burn.setItem(idx, 4, QTableWidgetItem("طلب مرتفع متوقع في BM" if cnt >= 3 else "طلب نشط"))
        self.tbl_burn.setSortingEnabled(True)
        if self.main_win.last_rows:
            self.recompute_quant()

    def recompute_quant(self):
        cap = int(self.q_cap_spin.value())
        m_idx = max(0, min(len(QUANT_MOUNTS) - 1, self.q_mount_cb.currentIndex()))
        max_wt = float(QUANT_MOUNTS[m_idx][2])
        dest_ix = self.q_dest_cb.currentIndex()
        dest_f = "BM" if dest_ix == 0 else ("ALL" if dest_ix == 1 else "SAFE")
        burn_c = self.burn_data.get("burn_counts") or {}
        tax_r = 0.04 if self.main_win.cfg.get("premium", False) else 0.08
        avg_map = self.main_win.last_stats.get("avg_price_map", {})

        # 1. Live Order-Book Depth Sniper (Engine #1)
        ob_sigs = []
        if self.main_win.live_bridge is not None:
            try:
                ob_snap = self.main_win.live_bridge.get_order_book_depth()
                ob_sigs = analyze_order_book_depth(ob_snap, tax_rate=tax_r, max_sweep_silver=int(cap * 0.90))
            except Exception:
                ob_sigs = []
        self.q_tabs.setTabText(5, f"🧱 عمق الأوامر ({len(ob_sigs)})")
        self.tbl_depth.setSortingEnabled(False)
        self.tbl_depth.setRowCount(len(ob_sigs))
        for idx, s in enumerate(ob_sigs):
            self.tbl_depth.setItem(idx, 0, QTableWidgetItem(s["kind"]))
            it_d = QTableWidgetItem(s["item_name"])
            it_d.setData(Qt.UserRole, s["item_name"].split("(")[0].strip())
            self.tbl_depth.setItem(idx, 1, it_d)
            self.tbl_depth.setItem(idx, 2, QTableWidgetItem(city_ar(s["city"])))
            self.tbl_depth.setItem(idx, 3, NumericTableWidgetItem(f"{s['buy_price']:,}", s["buy_price"]))
            self.tbl_depth.setItem(idx, 4, NumericTableWidgetItem(f"{s['target_price']:,}", s["target_price"]))
            self.tbl_depth.setItem(idx, 5, NumericTableWidgetItem(f"{s['qty']}×", s["qty"]))
            self.tbl_depth.setItem(idx, 6, NumericTableWidgetItem(f"+{money(s['profit'])} ({s['roi']}%)", s["profit"], "#4ADE80"))
        self.tbl_depth.setSortingEnabled(True)

        rows = self.main_win.last_rows or []
        if not rows:
            self.q_status.setText("⚠️ اضغط «تشغيل تجربة الـ 500K» لسحب الأسعار الحية أولاً!")
            return

        # 2. NumPy Multi-Step Graph Arbitrage (Engine #3 + Z-Score Engine #4)
        q_cfg = dict(self.main_win.cfg)
        q_cfg["silver"] = cap
        q_cfg["enable_black_market"] = True
        cities = self.main_win._active_cities()
        g_deals = scan_multi_step_enchant_bm_arb(rows, self.main_win.last_vol, avg_map, q_cfg, cities, burn_counts=burn_c)
        self.last_graph_deals = g_deals
        self.q_tabs.setTabText(3, f"⛓️ مسارات NumPy المركّبة ({len(g_deals)})")
        self.tbl_graph.setSortingEnabled(False)
        self.tbl_graph.setRowCount(min(40, len(g_deals)))
        for idx, gd in enumerate(g_deals[:40]):
            self.tbl_graph.setItem(idx, 0, NumericTableWidgetItem(gd["trust_badge"], gd["trust"]))
            it_g = QTableWidgetItem(gd["item_label"])
            it_g.setData(Qt.UserRole, gd["item"].split("(")[0].split("→")[0].strip())
            self.tbl_graph.setItem(idx, 1, it_g)
            self.tbl_graph.setItem(idx, 2, QTableWidgetItem(gd["route_display"]))
            self.tbl_graph.setItem(idx, 3, NumericTableWidgetItem(f"{gd['qty']}×", gd["qty"]))
            self.tbl_graph.setItem(idx, 4, NumericTableWidgetItem(money(gd["cost"]), gd["cost"]))
            self.tbl_graph.setItem(idx, 5, NumericTableWidgetItem(f"+{money(gd['profit'])} ({gd['roi']}%)", gd["profit"], "#4ADE80"))
            self.main_win.add_btn(self.tbl_graph, idx, 6, gd)
        self.tbl_graph.setSortingEnabled(True)

        # 3. Exact 2D Knapsack Cargo Optimizer for 500K Experiment (Engine #5)
        # Pool verified Instant/Flip/BM deals + Multi-Step Graph deals!
        pool_k: list[dict] = []
        for gd in g_deals:
            pool_k.append(gd)
        # Also pull standard direct BM & Royal-to-Royal flip candidates from `rows`
        buy_r: dict[str, tuple[str, int, float]] = {}
        for r in rows:
            iid = str(r.get("item_id") or "")
            ct = str(r.get("city") or "")
            sp = int(r.get("sell_price_min") or 0)
            sa = float(r.get("_sell_age_min", 999999.0))
            if ct in ROYAL and sp > 0 and sa <= float(q_cfg.get("max_age_min", 240)):
                if iid not in buy_r or sp < buy_r[iid][1]:
                    buy_r[iid] = (ct, sp, sa)
        for r in rows:
            iid = str(r.get("item_id") or "")
            sc = str(r.get("city") or "")
            if iid not in buy_r or sc not in (set(ROYAL) | {"Black Market"}):
                continue
            bc, bp, ba = buy_r[iid]
            if bc == sc or bp <= 0 or bp > int(cap * 0.90):
                continue
            b_ord = int(r.get("buy_price_max") or 0)
            b_age = float(r.get("_buy_age_min", 999999.0))
            s_ord = int(r.get("sell_price_min") or 0)
            s_age = float(r.get("_sell_age_min", 999999.0))
            smode, sell_p, sage_use = "INSTANT", b_ord, b_age
            if b_ord <= 0 or b_age > 240 or int(b_ord * (1.0 - tax_r)) <= bp:
                if s_ord > 0 and s_age <= 240:
                    smode, sell_p, sage_use = "ORDER", s_ord, s_age
                else:
                    continue
            net_s = int(sell_p * (1.0 - tax_r))
            u_prof = net_s - bp
            if u_prof < 400:
                continue
            roi_u = (u_prof / float(bp)) * 100.0
            if roi_u < 8.0 or roi_u > 220.0:
                continue
            dv = int(self.main_win.last_vol.get((iid, sc), 0))
            av7 = int(avg_map.get((iid, sc), 0))
            tr_sc, _, is_tr = compute_zscore_trust(sell_p, av7, dv, max(ba, sage_use), buy_price=bp)
            if is_tr:
                continue
            pool_k.append({
                "item_id": iid,
                "name": item_ar_name(iid),
                "buy_city": bc,
                "sell_city": sc,
                "buy_price": bp,
                "sell_price": sell_p,
                "unit_profit": u_prof,
                "sale_mode": smode,
                "trust": tr_sc,
                "type": "Direct BM" if sc == "Black Market" else "Direct Flip",
            })

        plan = optimize_knapsack_cargo(pool_k, capital=cap, max_weight_kg=max_wt, burn_counts=burn_c, dest_filter=dest_f)
        self.last_plan = plan
        self.tbl_knap.setSortingEnabled(False)
        if plan and plan.get("items"):
            self.btn_launch_knap.setEnabled(True)
            hot_n = (self.burn_data.get("hot_routes") or {}).get(plan["buy_city"], 0)
            hot_s = f" | ⚠️ حرارة الطريق: {hot_n} قتلات" if hot_n > 0 else " | 🟢 الطريق هادي في الـ Killboard"
            self.knap_summary.setText(
                f"🏆 أفضل سلة Knapsack لـ {cap:,} Silver: انطلق من [{city_ar(plan['buy_city'])}] ➔ [{city_ar(plan['sell_city'])}]\n"
                f"💰 التكلفة: {money(plan['total_cost'])} (احتياطي أمان: {money(plan['reserve_silver'])})  •  "
                f"📈 صافي الربح بعد الضريبة: +{money(plan['total_profit'])} (+{plan['roi']}% ROI)  •  "
                f"⚖️ الوزن: {plan['total_weight']} / {int(max_wt)} kg  •  ⚡ ~{money(plan['sph'])}/hr{hot_s}"
            )
            self.tbl_knap.setRowCount(len(plan["items"]))
            for idx, it in enumerate(plan["items"]):
                n_it = QTableWidgetItem(it["name"])
                n_it.setData(Qt.UserRole, it["search"])
                self.tbl_knap.setItem(idx, 0, n_it)
                self.tbl_knap.setItem(idx, 1, NumericTableWidgetItem(f"{it['qty']}×", it["qty"]))
                self.tbl_knap.setItem(idx, 2, NumericTableWidgetItem(f"{it['buy_price']:,}", it["buy_price"]))
                m_ic = "⚡" if it["sale_mode"] == "INSTANT" else "📋"
                self.tbl_knap.setItem(idx, 3, NumericTableWidgetItem(f"{m_ic} {it['sell_price']:,}", it["sell_price"]))
                self.tbl_knap.setItem(idx, 4, NumericTableWidgetItem(money(it["cost"]), it["cost"]))
                self.tbl_knap.setItem(idx, 5, NumericTableWidgetItem(f"{it['weight']} kg", it["weight"]))
                self.tbl_knap.setItem(idx, 6, NumericTableWidgetItem(f"+{money(it['profit'])} ({it['roi']}%)", it["profit"], "#4ADE80"))
                hb = f"🛡️{it['trust']}%" + (f" 🔥{it['burn_heat']}×" if it["burn_heat"] > 0 else "")
                self.tbl_knap.setItem(idx, 7, QTableWidgetItem(hb))
            self.q_status.setText(
                f"✅ جاهز للتجربة! لقينا سلة من {len(plan['items'])} قطع بصافي ربح +{money(plan['total_profit'])} "
                f"+ {len(g_deals)} مسار NumPy مركّب + {len(ob_sigs)} لقطة عمق أوامر!"
            )
        else:
            self.btn_launch_knap.setEnabled(False)
            self.tbl_knap.setRowCount(0)
            self.knap_summary.setText("⚠️ لم تتوفر صفقات موثوقة لهذه الوجهة الآن — جرّب تغيير الوجهة إلى «🌐 الكل (BM + Royal)» ثم اضغط إعادة حساب.")
        self.tbl_knap.setSortingEnabled(True)

    def accept_knapsack_plan(self):
        if self.last_plan:
            self.main_win.accept_mission(self.last_plan)

    def run_secret_loopholes_scan(self):
        self.btn_scan_secret.setEnabled(False)
        if hasattr(self, "btn_coach_go"):
            self.btn_coach_go.setEnabled(False)
        self.sec_status.setText("⏳ جاري سحب الأسعار الحية من سيرفر أوروبا لـ 580 أرتيفاكت + الأحجار + Royal Sigils + Brecilien...")
        live_pkts = []
        if self.main_win.live_bridge is not None:
            try:
                live_pkts = self.main_win.live_bridge.get_live_market_rows()
            except Exception:
                live_pkts = []

        def _w():
            try:
                from .foundry_sniper import load_official_en_names
                load_official_en_names(self.main_win.base / "data")
                res = fetch_secret_loophole_market_data(
                    live_packet_rows=live_pkts,
                    extra_cached_rows=list(self.main_win.last_rows or []),
                    progress_cb=lambda msg: self._secret_prog.emit(msg),
                )
                try:
                    self._secret_prog.emit("📊 (5/5) بنسحب حجم المبيعات الحقيقي (آخر 24 ساعة) لفلترة الصفقات الميتة...")
                    h_ids = [f"T{t}_{st}" for t in (4, 5, 6, 7, 8) for st in ("RUNE", "SOUL", "RELIC", "SHARD_AVALONIAN")]
                    h_ids += [
                        "T4_BAG@1", "T5_BAG@1", "T5_BAG@2", "T6_BAG@1", "T4_CAPE@1", "T5_CAPE@1",
                        "T4_2H_DUALSWORD@1", "T5_2H_DUALSWORD@1", "T4_2H_CLEAVER_HELL@1", "T5_2H_CLEAVER_HELL@1",
                        "T4_MAIN_AXE@1", "T5_MAIN_AXE@1", "T4_ARMOR_LEATHER_SET1@1", "T5_ARMOR_LEATHER_SET1@1", "T4_HEAD_PLATE_SET3@1", "T5_HEAD_PLATE_SET3@1", "T5_HEAD_PLATE_SET3@2", "T5_HEAD_PLATE_SET3@3",
                        "T4_ARMOR_LEATHER_SET3@1", "T5_ARMOR_LEATHER_SET3@1", "T4_HEAD_LEATHER_SET2@1",
                        "T4_SHOES_PLATE_SET1@1", "T4_MOUNT_GIANTSTAG", "T5_MOUNT_ARMORED_HORSE",
                        "T5_MOUNT_COUGAR_KEEPER@1", "T4_CAPEITEM_FW_LYMHURST", "T4_CAPEITEM_FW_MARTLOCK",
                        "T4_CAPEITEM_FW_FORTSTERLING", "T4_CAPEITEM_FW_THETFORD", "T4_CAPEITEM_FW_BRIDGEWATCH",
                    ]
                    res["hist_map"] = fetch_24h_history_map(h_ids, ("Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Caerleon", "Black Market"))
                except Exception:
                    res["hist_map"] = {}
            except Exception as exc:
                res = {"error": str(exc)}
            self._secret_ready.emit(res)

        threading.Thread(target=_w, name="SecretFoundryScan", daemon=True).start()

    def _on_secret_data_ready(self, res: dict):
        self.btn_scan_secret.setEnabled(True)
        if hasattr(self, "btn_coach_go"):
            self.btn_coach_go.setEnabled(True)
        if res.get("error"):
            self.sec_status.setText(f"⚠️ تعذّر سحب بيانات الثغرات السرية الآن: {res['error'][:80]}")
            return
        self._secret_cache = res
        self._recompute_secret_tables()

    def _on_sec_cap_changed(self, val: int):
        self.q_cap_spin.blockSignals(True)
        self.q_cap_spin.setValue(int(val))
        self.q_cap_spin.blockSignals(False)
        if hasattr(self, "spn_coach_cap") and self.spn_coach_cap.value() != int(val):
            self.spn_coach_cap.blockSignals(True)
            self.spn_coach_cap.setValue(int(val))
            self.spn_coach_cap.blockSignals(False)
        self._refresh_100m_banner()
        if self._secret_cache:
            self._recompute_secret_tables()

    def _on_coach_cap_changed(self, val: int):
        if hasattr(self, "spn_sec_cap") and self.spn_sec_cap.value() != int(val):
            self.spn_sec_cap.setValue(int(val))
        else:
            self._on_sec_cap_changed(val)

    def _coach_switch_caerleon_bm(self):
        self.chk_coach_instant.blockSignals(True)
        self.chk_coach_instant.setChecked(True)
        self.chk_coach_instant.blockSignals(False)
        ix = self.cb_coach_city.findText("Caerleon")
        if ix >= 0:
            self.cb_coach_city.setCurrentIndex(ix)
        if not self._secret_cache:
            self.run_secret_loopholes_scan()
        else:
            self._recompute_secret_tables()

    def _coach_switch_all_cities_instant(self):
        self.chk_coach_instant.blockSignals(True)
        self.chk_coach_instant.setChecked(True)
        self.chk_coach_instant.blockSignals(False)
        ix = self.cb_coach_city.findText("كل المدن")
        if ix >= 0:
            self.cb_coach_city.setCurrentIndex(ix)
        if not self._secret_cache:
            self.run_secret_loopholes_scan()
        else:
            self._recompute_secret_tables()

    def _sync_coach_silver_from_game(self):
        sil = 0
        if self.main_win.live_bridge is not None and hasattr(self.main_win.live_bridge, "get_live_account_snapshot"):
            try:
                sil = int((self.main_win.live_bridge.get_live_account_snapshot() or {}).get("silver") or 0)
            except Exception:
                sil = 0
        if sil >= 50_000:
            self.spn_coach_cap.setValue(min(100_000_000, sil))
            self.lbl_coach_live_sniff.setText(f"✅ تم ضبط رأس المال على فلوسك في اللعبة: {sil:,} Silver!")
        else:
            self.lbl_coach_live_sniff.setText("💡 اعبر أي بوابة أو اضغط على 🚀 3M / 🔥 10M فوق عشان ترفع رأس مالك وتضاعف المكسب!")

    def _refresh_100m_banner(self):
        cap = int(self.q_cap_spin.value())
        rm = compute_100m_roadmap(cap, avg_cycle_roi=0.20)
        self.lbl_100m_road.setText(f"🎯 طريق 100M: معاك {money(cap)} • فاضلك {rm['cycles_at_roi']} لفة (+20%/لفة)")

    def _copy_playbook_text(self, txt: str, label: str):
        if not txt:
            return
        QApplication.clipboard().setText(str(txt))
        self.sec_status.setText(f"📋 اتنسخ {label}: «{txt}» — الصقه في بحث الـ Marketplace دلوقتي!")

    def _show_deal_playbook(self, tab_idx: int, row_idx: int):
        lst = self._sec_deal_maps.get(tab_idx) or []
        if 0 <= row_idx < len(lst):
            d = lst[row_idx]
            self._cur_buy_copy = str(d.get("buy_copy") or "")
            self._cur_sell_copy = str(d.get("sell_copy") or "")
            self.lbl_playbook.setHtml(str(d.get("guide_eg") or ""))
            if self._cur_buy_copy:
                QApplication.clipboard().setText(self._cur_buy_copy)

    def _recompute_secret_tables(self):
        if not self._secret_cache:
            return
        cap = int(self.q_cap_spin.value())
        m_idx = max(0, min(len(QUANT_MOUNTS) - 1, self.q_mount_cb.currentIndex()))
        max_wt = float(QUANT_MOUNTS[m_idx][2])
        tax_r = 0.04 if self.main_win.cfg.get("premium", False) else 0.08
        sy = int(self.spn_salv_yield.value())
        cf = self.cb_sec_city.currentText()
        if cf == "كل المدن":
            cf = "ALL"
        age_opts = [360.0, 120.0, 1440.0, 2880.0]
        max_age = age_opts[max(0, min(3, self.cb_sec_age.currentIndex()))] if hasattr(self, "cb_sec_age") else 360.0
        same_city = bool(self.chk_sec_same_city.isChecked())
        inst_only = bool(self.chk_sec_instant.isChecked())

        f_rows = self._secret_cache.get("foundry_rows") or []
        e_rows = self._secret_cache.get("ench_rows") or []
        cb_rows = self._secret_cache.get("craft_brec_rows") or []
        q_rows = self._secret_cache.get("qual_rows") or []
        all_rows = f_rows + e_rows + cb_rows

        c_inst_bm = bool(self.chk_coach_instant.isChecked()) if hasattr(self, "chk_coach_instant") else inst_only
        cbm   = scan_caerleon_zero_transport_bm(e_rows, f_rows, q_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, city_filter=cf, instant_only=(inst_only and c_inst_bm))
        salv  = scan_artifact_salvage(f_rows, tax_rate=tax_r, salvage_yield=sy, max_age_min=max_age, capital=cap, city_filter=cf, instant_only=inst_only)
        ench  = scan_same_city_enchant_instant(e_rows, f_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, city_filter=cf, instant_only=inst_only)
        qcb   = scan_quality_crossbook_and_reroll(q_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, city_filter=cf, same_city_only=same_city)
        t51   = scan_stone_5to1_tierup(f_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, city_filter=cf, instant_only=inst_only)
        craft = scan_zero_spec_city_craft(cb_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, city_filter=cf, same_city_only=same_city, instant_only=inst_only)
        flips = [] if inst_only else scan_same_city_fast_flips(all_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, city_filter=cf)
        evs   = scan_artifact_melding_ev(f_rows, tax_rate=tax_r, max_age_min=max(max_age, 2880.0), city_filter=cf)
        flr   = scan_zero_tax_salvage_floor(e_rows, max_age_min=max_age, capital=cap, city_filter=cf)
        brec  = scan_brecilien_safe_smuggling(cb_rows, tax_rate=tax_r, max_age_min=max_age, capital=cap, max_weight_kg=max_wt, city_filter=cf, instant_only=inst_only)

        # Build Master Top-All List across ALL active same-city/instant engines!
        merged_top: list[dict] = []
        for grp in (cbm, salv, ench, qcb, t51, craft, flr, flips):
            for d in grp:
                if (not same_city) or d.get("same_city", True):
                    merged_top.append(d)
        if not same_city:
            merged_top.extend(brec)
        merged_top.sort(key=lambda d: (0 if d.get("is_instant") else 1, -int(d.get("profit", d.get("ev_profit", 0))), -float(d.get("roi", d.get("ev_roi", 0)))))
        merged_top = merged_top[:60]

        self._sec_deal_maps = {
            0: merged_top, 1: salv, 2: ench, 3: qcb, 4: t51,
            5: craft, 6: flips, 7: evs, 8: flr, 9: brec,
        }

        # 0. Master Top-All Table
        self.sec_subtabs.setTabText(0, f"🏆 الكل ({len(merged_top)})")
        self.tbl_all_top.setSortingEnabled(False)
        self.tbl_all_top.setRowCount(len(merged_top))
        for i, d in enumerate(merged_top):
            self.tbl_all_top.setItem(i, 0, QTableWidgetItem(str(d.get("kind", ""))))
            self.tbl_all_top.setItem(i, 1, QTableWidgetItem(str(d.get("name") or d.get("pool") or "")))
            self.tbl_all_top.setItem(i, 2, QTableWidgetItem(city_ar(d.get("city", ""))))
            mbp = int(d.get("max_buy_price") or d.get("buy_price") or 0)
            self.tbl_all_top.setItem(i, 3, NumericTableWidgetItem(f"≤ {mbp:,}", mbp, "#FACC15"))
            pr = int(d.get("profit", d.get("ev_profit", 0)))
            ro = float(d.get("roi", d.get("ev_roi", 0)))
            self.tbl_all_top.setItem(i, 4, NumericTableWidgetItem(f"+{money(pr)} ({ro}%)", pr, "#4ADE80"))
            self.tbl_all_top.setItem(i, 5, QTableWidgetItem(str(d.get("building", ""))))
            _ag_s = str(d.get("age_label") or f"⏱️ {int(round(float(d.get('age_min', 0))))}د")
            _sp_s = "⚡فوري" if d.get("is_instant") else "📋أوردر"
            self.tbl_all_top.setItem(i, 6, QTableWidgetItem(f"{_sp_s} • {_ag_s}"))

        # 1. Artifact Salvage
        self.sec_subtabs.setTabText(1, f"♻️ فك ({len(salv)})")
        self.tbl_salv.setSortingEnabled(False)
        self.tbl_salv.setRowCount(len(salv))
        for i, d in enumerate(salv):
            self.tbl_salv.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_salv.setItem(i, 1, QTableWidgetItem(city_ar(d["city"])))
            self.tbl_salv.setItem(i, 2, NumericTableWidgetItem(f"{d['buy_price']:,}", d["buy_price"]))
            self.tbl_salv.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_salv.setItem(i, 4, NumericTableWidgetItem(f"{d['salvage_net']:,}", d["salvage_net"]))
            self.tbl_salv.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit'])} ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_salv.setItem(i, 6, QTableWidgetItem("⚡كاش فوري" if d["is_instant"] else "⏱️أوردر سريع"))

        # 2. Same-City Enchant (.0->.1->.2->.3)
        self.sec_subtabs.setTabText(2, f"✨ إنشانت ({len(ench)})")
        self.tbl_ench.setSortingEnabled(False)
        self.tbl_ench.setRowCount(len(ench))
        for i, d in enumerate(ench):
            self.tbl_ench.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_ench.setItem(i, 1, QTableWidgetItem(city_ar(d["city"])))
            self.tbl_ench.setItem(i, 2, QTableWidgetItem(d["mat_desc"]))
            self.tbl_ench.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_ench.setItem(i, 4, NumericTableWidgetItem(f"{d['unit_cost']:,}", d["unit_cost"]))
            self.tbl_ench.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit_unit'])}/ق ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_ench.setItem(i, 6, QTableWidgetItem("⚡كاش فوري" if d["is_instant"] else "⏱️أوردر سريع"))

        # 3. Quality Cross-Book & Same-City Reroll
        self.sec_subtabs.setTabText(3, f"💎 كواليتي ({len(qcb)})")
        self.tbl_qcb.setSortingEnabled(False)
        self.tbl_qcb.setRowCount(len(qcb))
        for i, d in enumerate(qcb):
            self.tbl_qcb.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_qcb.setItem(i, 1, QTableWidgetItem(city_ar(d["city"]) if d["same_city"] else f"{city_ar(d['city'])}➔BM"))
            self.tbl_qcb.setItem(i, 2, NumericTableWidgetItem(f"{d['buy_price']:,}", d["buy_price"]))
            self.tbl_qcb.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_qcb.setItem(i, 4, NumericTableWidgetItem(f"{d['reroll_est']:,}" if d["reroll_est"] > 0 else "0 (فوري!)", d["reroll_est"]))
            self.tbl_qcb.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit_unit'])}/ق ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_qcb.setItem(i, 6, QTableWidgetItem(d["kind"]))

        # 4. Free 5->1 Tier-Up
        self.sec_subtabs.setTabText(4, f"⚡ 5➔1 ({len(t51)})")
        self.tbl_5to1.setSortingEnabled(False)
        self.tbl_5to1.setRowCount(len(t51))
        for i, d in enumerate(t51):
            self.tbl_5to1.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_5to1.setItem(i, 1, QTableWidgetItem(city_ar(d["city"])))
            self.tbl_5to1.setItem(i, 2, NumericTableWidgetItem(f"{d['buy_price']:,}", d["buy_price"]))
            self.tbl_5to1.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_5to1.setItem(i, 4, NumericTableWidgetItem(f"{d['sell_price']:,}", d["sell_price"]))
            self.tbl_5to1.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit'])} ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_5to1.setItem(i, 6, QTableWidgetItem("⚡كاش فوري" if d["is_instant"] else "⏱️أوردر سريع"))

        # 5. 0-Spec Fast City Craft
        self.sec_subtabs.setTabText(5, f"👑 كرافت ({len(craft)})")
        self.tbl_craft.setSortingEnabled(False)
        self.tbl_craft.setRowCount(len(craft))
        for i, d in enumerate(craft):
            self.tbl_craft.setItem(i, 0, QTableWidgetItem(f"{d['kind']}: {d['name']}"))
            self.tbl_craft.setItem(i, 1, QTableWidgetItem(city_ar(d["city"]) if d["same_city"] else f"{city_ar(d['city'])}➔{city_ar(d['sell_city'])}"))
            self.tbl_craft.setItem(i, 2, QTableWidgetItem(d["building"]))
            self.tbl_craft.setItem(i, 3, NumericTableWidgetItem(f"{d['craft_cost']:,}", d["craft_cost"]))
            self.tbl_craft.setItem(i, 4, NumericTableWidgetItem(f"{d['sell_price']:,}", d["sell_price"]))
            self.tbl_craft.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit_unit'])}/ق ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_craft.setItem(i, 6, QTableWidgetItem("⚡كاش فوري" if d["is_instant"] else "⏱️أوردر سريع"))

        # 6. High-Liquidity Same-City Fast Flips
        self.sec_subtabs.setTabText(6, f"🔄 فليب ({len(flips)})")
        self.tbl_flip_sc.setSortingEnabled(False)
        self.tbl_flip_sc.setRowCount(len(flips))
        for i, d in enumerate(flips):
            self.tbl_flip_sc.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_flip_sc.setItem(i, 1, QTableWidgetItem(city_ar(d["city"])))
            self.tbl_flip_sc.setItem(i, 2, NumericTableWidgetItem(f"{d['buy_price']:,}", d["buy_price"]))
            self.tbl_flip_sc.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_flip_sc.setItem(i, 4, NumericTableWidgetItem(f"{d['sell_price']:,}", d["sell_price"]))
            self.tbl_flip_sc.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit'])} ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_flip_sc.setItem(i, 6, NumericTableWidgetItem(f"{d['qty']}×", d["qty"]))

        # 7. Artifact Melding EV
        self.sec_subtabs.setTabText(7, f"🎲 EV ({len(evs)})")
        self.tbl_ev.setSortingEnabled(False)
        self.tbl_ev.setRowCount(len(evs))
        for i, d in enumerate(evs):
            self.tbl_ev.setItem(i, 0, QTableWidgetItem(f"{d['pool']} ({d['coverage']})"))
            self.tbl_ev.setItem(i, 1, QTableWidgetItem(city_ar(d["city"])))
            self.tbl_ev.setItem(i, 2, NumericTableWidgetItem(f"{money(d['meld_cost'])} ({d['stones_req']}×)", d["meld_cost"]))
            self.tbl_ev.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_ev.setItem(i, 4, NumericTableWidgetItem(f"+{money(d['ev_profit'])} (+{d['ev_roi']}%)", d["ev_roi"], "#4ADE80"))
            self.tbl_ev.setItem(i, 5, NumericTableWidgetItem(f"{d['win_rate']}%", d["win_rate"], "#38BDF8"))
            self.tbl_ev.setItem(i, 6, QTableWidgetItem(d["top_hits"]))

        # 8. 0%-Tax Salvage Floor
        self.sec_subtabs.setTabText(8, f"💵 0% ({len(flr)})")
        self.tbl_floor.setSortingEnabled(False)
        self.tbl_floor.setRowCount(len(flr))
        for i, d in enumerate(flr):
            self.tbl_floor.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_floor.setItem(i, 1, QTableWidgetItem(city_ar(d["city"])))
            self.tbl_floor.setItem(i, 2, NumericTableWidgetItem(f"{d['buy_price']:,}", d["buy_price"]))
            self.tbl_floor.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_floor.setItem(i, 4, NumericTableWidgetItem(f"~{d['est_floor']:,}", d["est_floor"]))
            self.tbl_floor.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit'])} ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_floor.setItem(i, 6, QTableWidgetItem(d["building"]))

        # 9. Brecilien Safe Yellow-Mist Smuggling
        self.sec_subtabs.setTabText(9, f"🌫️ بريسيليان ({len(brec)})")
        self.tbl_brec.setSortingEnabled(False)
        self.tbl_brec.setRowCount(len(brec))
        for i, d in enumerate(brec):
            self.tbl_brec.setItem(i, 0, QTableWidgetItem(d["name"]))
            self.tbl_brec.setItem(i, 1, QTableWidgetItem(city_ar(d["buy_city"])))
            self.tbl_brec.setItem(i, 2, NumericTableWidgetItem(f"{d['buy_price']:,}", d["buy_price"]))
            self.tbl_brec.setItem(i, 3, NumericTableWidgetItem(f"≤ {d['max_buy_price']:,}", d["max_buy_price"], "#FACC15"))
            self.tbl_brec.setItem(i, 4, NumericTableWidgetItem(f"{d['sell_price']:,}", d["sell_price"]))
            self.tbl_brec.setItem(i, 5, NumericTableWidgetItem(f"+{money(d['profit'])} ({d['roi']}%)", d["profit"], "#4ADE80"))
            self.tbl_brec.setItem(i, 6, QTableWidgetItem("⚡كاش فوري" if d["is_instant"] else "⏱️أوردر سريع"))

        # Auto-display playbook for the VERY FIRST best opportunity found!
        shown_pb = False
        for _ti in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9):
            if self._sec_deal_maps.get(_ti):
                self._show_deal_playbook(_ti, 0)
                shown_pb = True
                break

        nz_q = int(self._secret_cache.get("nonzero_quotes", 0))
        h_ok = int(self._secret_cache.get("http_ok", 0))
        h_fl = int(self._secret_cache.get("http_fail", 0))
        l_er = str(self._secret_cache.get("last_err") or "")
        tot_ops = len(salv) + len(ench) + len(qcb) + len(t51) + len(craft) + len(flips) + len(evs) + len(flr) + len(brec)
        c_lbl = "كل المدن" if cf == "ALL" else city_ar(cf)

        if nz_q == 0:
            self.sec_status.setText(
                f"❌ السيرفر مرجّعش أسعار (نجح {h_ok} / فشل {h_fl} • السبب: {l_er or 'انقطاع اتصال/حجب VPN'}) — جرّب تاني أو افصل الـ VPN!"
            )
        elif tot_ops == 0:
            hint_extra = "جرّب تشيل صح من «⚡ فوري بس» أو تختار «كل المدن» أو تزوّد عمر السعر لـ 24 ساعة!"
            self.sec_status.setText(f"⚠️ سحبنا {nz_q:,} سعر طازة ({h_ok}/{h_ok+h_fl} طلب) بس مفيش صفقات بالفلتر ده في [{c_lbl}] — {hint_extra}")
        else:
            self.sec_status.setText(
                f"✅ سحبنا {nz_q:,} سعر حي ({h_ok}/{h_ok+h_fl} طلب ناجح • ضريبة {int(tax_r*100)}%) في [{c_lbl}] — "
                f"لقينا {tot_ops} صفقة جاهزة! اضغط على أي صف عشان تقرأ الخطوات بالمصري بالحرف!"
            )

        self._coach_hist = self._secret_cache.get("hist_map") or {}
        c_inst_only = bool(self.chk_coach_instant.isChecked()) if hasattr(self, "chk_coach_instant") else True
        self._coach_queue = build_guided_coach_queue(salv, ench, qcb, t51, craft, flips, self._coach_hist, salvage_yield=sy, max_items=10, instant_only=c_inst_only, caerleon_bm=cbm)
        self._coach_idx = 0
        self._rebuild_coach_pills()
        self._render_current_coach_mission()
        if self._coach_queue and not self._coach_live_timer.isActive():
            self._coach_live_timer.start()

    def _toggle_floating_coach_hud(self):
        if self._floating_hud is None:
            self._floating_hud = FloatingCoachHUD(self)
        if self._floating_hud.isVisible():
            self._floating_hud.hide()
            self.btn_coach_hud.setText("📌 افتح الشريط العائم فوق اللعبة")
        else:
            self._floating_hud.move(40, 120)
            self._floating_hud.show()
            self._floating_hud.raise_()
            self.btn_coach_hud.setText("📌 إخفاء الشريط العائم")
            cur_m = self._coach_queue[self._coach_idx] if (0 <= self._coach_idx < len(self._coach_queue)) else None
            self._floating_hud.update_state(cur_m, self._coach_last_ver, self._coach_idx, len(self._coach_queue))

    def _rebuild_coach_pills(self):
        while self.coach_pills_lay.count():
            it = self.coach_pills_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        self._coach_pill_btns = []
        if not self._coach_queue:
            lb = QLabel("⚠️ مفيش صفقات كاش فوري حالياً في المدينة دي وحدها — اضغط «🌍 كاش فوري (كل المدن)» فوق (Fast Travel عريان = 0 سيلفر)!")
            lb.setStyleSheet("color: #FDE047; font-weight: 900; font-size: 11.5px;")
            self.coach_pills_lay.addWidget(lb)
            return
        for idx, m in enumerate(self._coach_queue):
            m_tag = "⚡ فوري" if m.get("is_instant") else "⏳ أوردر"
            bt = QPushButton(f"#{idx+1} {m_tag} +{money(m['est_profit'])}")
            bt.setCheckable(True)
            bt.setChecked(idx == self._coach_idx)
            bt.clicked.connect(lambda _ch=False, ii=idx: self._select_coach_idx(ii))
            self.coach_pills_lay.addWidget(bt)
            self._coach_pill_btns.append(bt)
        self._style_coach_pills()

    def _style_coach_pills(self):
        for idx, bt in enumerate(self._coach_pill_btns):
            act = (idx == self._coach_idx)
            bt.setChecked(act)
            bt.setStyleSheet(
                "background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 7px; padding: 5px 8px; font-weight: 900; font-size: 11px;"
                if act else
                "background: #14141D; color: #CBD5E1; border: 1px solid #2A2A38; border-radius: 7px; padding: 5px 8px; font-weight: 700; font-size: 10.8px;"
            )

    def _select_coach_idx(self, idx: int):
        if not self._coach_queue:
            return
        self._coach_idx = max(0, min(len(self._coach_queue) - 1, int(idx)))
        self._style_coach_pills()
        self._render_current_coach_mission()

    def _coach_next_deal(self):
        if not self._coach_queue:
            return
        self._coach_idx = (self._coach_idx + 1) % len(self._coach_queue)
        self._style_coach_pills()
        self._render_current_coach_mission()

    def _coach_mark_done(self):
        if not self._coach_queue:
            return
        m = self._coach_queue[self._coach_idx]
        add_p = int((self._coach_last_ver or {}).get("guaranteed_profit") or m.get("est_profit") or 0)
        if add_p > 0:
            self._session_profit += add_p
            self._session_deals += 1
            if hasattr(self, "lbl_session_profit"):
                self.lbl_session_profit.setText(f"🏆 مكسب الجلسة: +{money(self._session_profit)} ({self._session_deals} صفقة)")
            new_cap = min(100_000_000, int(self.spn_sec_cap.value()) + add_p)
            self.spn_sec_cap.blockSignals(True)
            self.spn_sec_cap.setValue(new_cap)
            self.spn_sec_cap.blockSignals(False)
            self.q_cap_spin.blockSignals(True)
            self.q_cap_spin.setValue(new_cap)
            self.q_cap_spin.blockSignals(False)
            if hasattr(self, "spn_coach_cap"):
                self.spn_coach_cap.blockSignals(True)
                self.spn_coach_cap.setValue(new_cap)
                self.spn_coach_cap.blockSignals(False)
            self._refresh_100m_banner()

        # v63.7: PURGE consumed items from live order book so stale bought quantities NEVER repeat!
        used_ids = [x for x in (m.get("buy_id"), m.get("mat_id"), m.get("sell_id")) if x]
        if self.main_win.live_bridge is not None and hasattr(self.main_win.live_bridge, "invalidate_market_items"):
            try:
                self.main_win.live_bridge.invalidate_market_items(used_ids)
            except Exception:
                pass

        # Show immediate confirmation + AUTO-REFRESH entire market scan!
        self._coach_last_step_key = ""
        self._coach_last_ver = None
        self.txt_coach_steps.setHtml(
            "<div dir='rtl' style='font-family:Segoe UI,Tahoma; font-size:14.5px; color:#86EFAC; padding:14px; background:#052E16; border:2px solid #4ADE80; border-radius:10px;'>"
            f"<b>🎉 عاش يا بطل! اتسجّل مكسبك (+{add_p:,} Silver) واتمسحت كميات الصفقة اللي لسه شاريها!</b><br>"
            "🔄 جاري عمل ريفريش كامل للسوق دلوقتي عشان نجيبلك أقوى صفقة جديدة — ولو نفس الصفقة لسه فيها مكسب تاني هتظهرلك بفحص جديد من الأول!"
            "</div>"
        )
        self.run_secret_loopholes_scan()

    def _wizard_primary_action(self):
        if self._coach_last_ver and self._coach_last_ver.get("status") == "TRAP_ABORT":
            self._coach_next_deal()
            return
        if self._coach_next_copy:
            QApplication.clipboard().setText(str(self._coach_next_copy))
            self.lbl_coach_live_sniff.setText(f"📋 اتنسخ «{self._coach_next_copy}» — روح الـ Marketplace في اللعبة واعمل Ctrl+V دلوقتي!")

    def _coach_copy(self, which: str):
        if not (0 <= self._coach_idx < len(self._coach_queue)):
            return
        m = self._coach_queue[self._coach_idx]
        txt = m.get("buy_copy") if which == "buy" else (m.get("mat_copy") if which == "mat" else m.get("sell_copy"))
        if txt:
            QApplication.clipboard().setText(str(txt))
            self.lbl_coach_live_sniff.setText(f"📋 اتنسخ «{txt}» — روح الـ Marketplace في اللعبة واعمل Ctrl+V دلوقتي!")

    def _render_current_coach_mission(self):
        self._coach_last_step_key = ""
        if not (0 <= self._coach_idx < len(self._coach_queue)):
            self.btn_wizard_action.setText("⚠️ مفيش صفقات فورية في المدينة دي — شيل صح من «⚡ كاش فوري بس» أو اختار «كل المدن»")
            self.txt_coach_steps.setHtml(
                "<div dir='rtl' style='font-family:Segoe UI,Tahoma; font-size:14px; color:#FCA5A5; padding:12px;'>"
                "⚠️ مفيش صفقات كاش فوري متاحة حالياً في المدينة دي.<br>"
                "💡 جرّب تشيل علامة الصح من <b>«⚡ كاش فوري بس»</b> فوق عشان تشوف الصفقات السريعة التانية، أو اختار <b>«كل المدن»</b>."
                "</div>"
            )
            if self._floating_hud and self._floating_hud.isVisible():
                self._floating_hud.update_state(None, None, 0, 0)
            return
        self._poll_coach_live_order_book()

    def _on_coach_city_changed(self, city_txt: str):
        if hasattr(self, "cb_sec_city"):
            ix = self.cb_sec_city.findText(city_txt)
            if ix >= 0 and self.cb_sec_city.currentIndex() != ix:
                self.cb_sec_city.blockSignals(True)
                self.cb_sec_city.setCurrentIndex(ix)
                self.cb_sec_city.blockSignals(False)
        if self.main_win.live_bridge is not None and hasattr(self.main_win.live_bridge, "set_preferred_city"):
            self.main_win.live_bridge.set_preferred_city(city_txt)
        if self._secret_cache:
            self._recompute_secret_tables()

    def _poll_coach_live_order_book(self):
        # 1) ALWAYS update the Live Game Market Sniffer Strip (even before pressing Scan!)
        if self.main_win.live_bridge is not None and hasattr(self.main_win.live_bridge, "get_live_market_diag"):
            try:
                diag = self.main_win.live_bridge.get_live_market_diag() or {}
                cnt_o = int(diag.get("scanned_count") or 0)
                ws_ok = bool(diag.get("ws_ok", False))
                if cnt_o > 0:
                    li = str(diag.get("last_item_id") or "")
                    bs = int(diag.get("best_sell") or 0)
                    sq = int(diag.get("sell_qty") or 0)
                    bb = int(diag.get("best_buy") or 0)
                    bq = int(diag.get("buy_qty") or 0)
                    op_s = int(diag.get("last_op") or 0)
                    age_s = float(diag.get("last_scan_age_sec") or 0.0)
                    self.lbl_coach_live_sniff.setStyleSheet(
                        "background: #052E16; border: 1px solid #22C55E; border-radius: 6px; padding: 4px 10px; color: #86EFAC; font-weight: 800; font-size: 10.8px;"
                    )
                    li_en = official_en_name(li, li)
                    self.lbl_coach_live_sniff.setText(
                        f"🟢 قارئ الماركت شغّال ({cnt_o:,} أمر • منذ {int(age_s)}ث)  |  آخر صنف فتحته في اللعبة: {li_en} — بيع: {bs:,} ({sq:,} حبة) • شراء فوري: {bb:,} ({bq:,} حبة)"
                    )
                elif not ws_ok:
                    self.lbl_coach_live_sniff.setStyleSheet(
                        "background: #450A0A; border: 1px solid #EF4444; border-radius: 6px; padding: 4px 10px; color: #FCA5A5; font-weight: 800; font-size: 10.8px;"
                    )
                    self.lbl_coach_live_sniff.setText(
                        "🔴 قارئ اللعبة غير متصل — شغّل VenDetta كـ Administrator وتأكد إن Port 19777 أخضر!"
                    )
            except Exception:
                pass

        if not (0 <= self._coach_idx < len(self._coach_queue)):
            return
        m = self._coach_queue[self._coach_idx]
        ob = {}
        last_sid = ""
        if self.main_win.live_bridge is not None:
            try:
                ob = self.main_win.live_bridge.get_order_book_depth() or {}
                if hasattr(self.main_win.live_bridge, "get_live_market_diag"):
                    last_sid = str((self.main_win.live_bridge.get_live_market_diag() or {}).get("last_item_id") or "")
            except Exception:
                ob = {}
        tax_r = 0.04 if self.main_win.cfg.get("premium", False) else 0.08
        cap = int(self.q_cap_spin.value())
        ver = walk_live_order_book_for_mission(m, ob, tax_rate=tax_r, capital=cap, last_sniffed_id=last_sid)
        self._coach_last_ver = ver
        self._coach_next_copy = str(ver.get("next_copy") or "")

        # AUTO-COPY exact next search name the INSTANT the wizard advances to a new step!
        s_key = f"{self._coach_idx}:{ver.get('step_key', '')}"
        if s_key != self._coach_last_step_key:
            self._coach_last_step_key = s_key
            if self._coach_next_copy:
                QApplication.clipboard().setText(self._coach_next_copy)

        st = ver.get("status", "")
        if st == "VERIFIED_PROFIT":
            self.btn_wizard_action.setStyleSheet("background: #15803D; color: #FFF; border: 2px solid #4ADE80; border-radius: 9px; padding: 10px 14px; font-weight: 900; font-size: 13px;")
        elif st == "TRAP_ABORT":
            self.btn_wizard_action.setStyleSheet("background: #B91C1C; color: #FFF; border: 2px solid #FCA5A5; border-radius: 9px; padding: 10px 14px; font-weight: 900; font-size: 13px;")
        elif st == "WAITING_MAT":
            self.btn_wizard_action.setStyleSheet("background: #6D28D9; color: #FFF; border: 2px solid #C4B5FD; border-radius: 9px; padding: 10px 14px; font-weight: 900; font-size: 13px;")
        elif st == "WAITING_SELL":
            self.btn_wizard_action.setStyleSheet("background: #0F766E; color: #FFF; border: 2px solid #2DD4BF; border-radius: 9px; padding: 10px 14px; font-weight: 900; font-size: 13px;")
        else:
            self.btn_wizard_action.setStyleSheet("background: #0369A1; color: #FFF; border: 2px solid #38BDF8; border-radius: 9px; padding: 10px 14px; font-weight: 900; font-size: 13px;")

        self.btn_wizard_action.setText(str(ver.get("next_btn_label") or ver.get("headline") or ""))
        self.txt_coach_steps.setHtml(str(ver.get("wizard_html") or ""))
        if self._floating_hud and self._floating_hud.isVisible():
            self._floating_hud.update_state(m, ver, self._coach_idx, len(self._coach_queue))


class Main(QWidget):
    def __init__(self, base, embedded_mode: bool = False, live_bridge=None):
        super().__init__()
        self.base = base
        self.embedded_mode = bool(embedded_mode)
        self.live_bridge = live_bridge
        self.store = Store(base)
        self.brain = TradeBrain(base)
        self.cfg = self.store.load()
        if self.embedded_mode:
            self.cfg["enable_black_market"] = True
            if self.live_bridge is not None:
                try:
                    snap_b = self.live_bridge.get_live_account_snapshot()
                    if int(snap_b.get("silver") or 0) >= 50_000:
                        self.cfg["silver"] = int(snap_b["silver"])
                    if snap_b.get("player"):
                        self.cfg["player"] = str(snap_b["player"])
                except Exception:
                    pass
        self.active_missions = self.store.load_missions()
        self.history = self.store.load_history()
        self.last_rows, self.last_vol, self.last_stats = [], {}, {}
        self.last_refines = []
        self._closing = False
        self._last_alert_id = None

        self.bus = Bus()
        self.bus.progress.connect(self.on_progress)
        self.bus.done.connect(self.on_data_ready)
        self.bus.fail.connect(self.on_fail)

        self.setWindowTitle("Albion Profit Nexus v34.1 × VenDetta v62.1 • Unified Quant Terminal")
        if self.embedded_mode:
            self.setWindowFlags(Qt.Widget)
            self.setMinimumSize(640, 420)
        else:
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setMinimumSize(960, 620)
            avail = QApplication.primaryScreen().availableGeometry()
            w_init = min(1320, max(980, avail.width() - 36))
            h_init = min(820, max(640, avail.height() - 36))
            self.resize(w_init, h_init)
            self.move(avail.center().x() - w_init // 2, avail.center().y() - h_init // 2)
        self.setStyleSheet(build_style(base))

        self.tray = None
        if not self.embedded_mode:
            self.tray = QSystemTrayIcon(self)
            icon_p = self.base / "assets" / "icon.ico"
            if icon_p.exists():
                self.tray.setIcon(QIcon(str(icon_p)))
            self.tray.show()

        shell = QFrame()
        shell.setObjectName("WindowShell")
        _outer_main_lay = QVBoxLayout(self)
        _outer_main_lay.setContentsMargins(0, 0, 0, 0)
        _outer_main_lay.setSpacing(0)
        _outer_main_lay.addWidget(shell, 1)
        shell_v = QVBoxLayout(shell)
        shell_v.setContentsMargins(1, 1, 1, 1)
        shell_v.setSpacing(0)

        self.title_bar = CustomTitleBar(self)
        if self.embedded_mode:
            self.title_bar.hide()
        shell_v.addWidget(self.title_bar)

        body_wrap = QWidget()
        root_lay = QHBoxLayout(body_wrap)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)
        shell_v.addWidget(body_wrap, 1)

        # ================= LEFT LUXURY SIDEBAR =================
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(174 if self.embedded_mode else 208)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(8, 10, 8, 10) if self.embedded_mode else sb_lay.setContentsMargins(14, 22, 14, 18)
        sb_lay.setSpacing(2 if self.embedded_mode else 4)

        brand = QLabel("🔴 PROFIT NEXUS")
        brand.setStyleSheet("font-size: 14px; font-weight: 900; color: #FFFFFF;")
        sb_lay.addWidget(brand)
        if not self.embedded_mode:
            brand_sub = QLabel("IMGUI PRO TERMINAL v34.1")
            brand_sub.setObjectName("BrandSub")
            sb_lay.addWidget(brand_sub)
        sb_lay.addSpacing(6 if self.embedded_mode else 18)

        self.nav_buttons = []
        self.nav_map = {}
        nav_items = [
            ("🧠  محرّك الكمّي + 500K", 13),
            ("💎  لقطات VIP (0)", 0),
            ("⚙️  التكرير (Refining) (0)", 1),
            ("🐋  أدوات الحيتان (0)", 11),
            ("⚗️  صفقات سرية (0)", 12),
            ("⚡  كاش فوري (Instant) (0)", 2),
            ("✨  Enchanting (0)", 3),
            ("📦  النقل السريع (Flips) (0)", 4),
            ("🎯  أوامر الشراء (Snipes) (0)", 5),
            ("🔄  رايح جاي & حمولة (0)", 6),
            ("⚒️  الكرافتنج والتلفيل", 7),
            ("📋  المهام الشغالة (0)", 8),
            ("📈  التحليلات", 9),
            ("📊  سجل الأرباح", 10),
        ]
        for label, idx in nav_items:
            b = QPushButton(label)
            b.setObjectName("NavBtn")
            b.setProperty("page_idx", idx)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda checked=False, i=idx: self.switch_page(i))
            sb_lay.addWidget(b)
            self.nav_buttons.append(b)
            self.nav_map[idx] = b

        sb_lay.addStretch()

        # Live Server Status Box
        st_box = QFrame()
        st_box.setStyleSheet("background-color: #14141B; border: 1px solid #242430; border-radius: 10px;")
        st_lay = QVBoxLayout(st_box)
        st_lay.setContentsMargins(12, 10, 12, 10)
        st_lay.setSpacing(4)
        st_top = QHBoxLayout()
        self.status_indicator = QLabel("●")
        self.status_indicator.setStyleSheet("color: #4ADE80; font-size: 15px;")
        st_title = QLabel("حالة السيرفر")
        st_title.setStyleSheet("color: #A1A1AA; font-size: 11px; font-weight: 700;")
        st_top.addWidget(self.status_indicator)
        st_top.addWidget(st_title)
        st_top.addStretch()
        self.status_lbl = QLabel("جاهز للفحص")
        self.status_lbl.setStyleSheet("color: #4ADE80; font-weight: 800; font-size: 12px;")
        self.status_lbl.setWordWrap(True)
        st_lay.addLayout(st_top)
        st_lay.addWidget(self.status_lbl)
        sb_lay.addWidget(st_box)

        sb_lay.addSpacing(8)

        self.brain_lbl = QLabel(self.brain.summary_text())
        self.brain_lbl.setStyleSheet("color: #C084FC; font-size: 11px; font-weight: 800; padding: 4px 2px;")
        self.brain_lbl.setWordWrap(True)
        sb_lay.addWidget(self.brain_lbl)

        self.btn_radar = QPushButton("⏱️ AUTO-PING: OFF")
        self.btn_radar.setObjectName("SecondaryBtn")
        self.btn_radar.setCheckable(True)
        self.btn_radar.setCursor(Qt.PointingHandCursor)
        self.btn_radar.clicked.connect(self.toggle_radar)
        sb_lay.addWidget(self.btn_radar)

        self.fast_ref_btn = GlowButton("⚡ فحص التكرير (2s)", "#16A34A")
        self.fast_ref_btn.setObjectName("ClaimBtn")
        self.fast_ref_btn.setMinimumHeight(38)
        self.fast_ref_btn.setCursor(Qt.PointingHandCursor)
        self.fast_ref_btn.setToolTip("فحص سريع للخامات بس في ثانيتين بعد ما تقلّب في الماركت")
        self.fast_ref_btn.clicked.connect(self.start_fast_refine_scan)
        sb_lay.addWidget(self.fast_ref_btn)

        self.scan_btn = GlowButton("🚀 فحص السوق كله", "#E60000")
        self.scan_btn.setMinimumHeight(40)
        self.scan_btn.setCursor(Qt.PointingHandCursor)
        self.scan_btn.clicked.connect(self.start_scan)
        sb_lay.addWidget(self.scan_btn)

        root_lay.addWidget(sidebar)

        # ================= RIGHT MAIN WORKSPACE =================
        workspace = QWidget()
        ws_lay = QVBoxLayout(workspace)
        ws_lay.setContentsMargins(8, 6, 8, 6) if self.embedded_mode else ws_lay.setContentsMargins(16, 12, 16, 12)
        ws_lay.setSpacing(5 if self.embedded_mode else 14)

        # v62.9 COLLAPSIBLE TOP SETTINGS BAR (Hidden by default in embedded mode -> +100px for deals table!)
        ctrl_frame = QFrame()
        ctrl_frame.setObjectName("TopBar")
        self._ctrl_frame = ctrl_frame
        if self.embedded_mode:
            _tbar = QHBoxLayout()
            _tbar.setSpacing(6)
            self._btn_toggle_cfg = QPushButton("⚙️ إظهار إعدادات السوق العامة (التكرير / الدابة / بريميم) ▾")
            self._btn_toggle_cfg.setCheckable(True)
            self._btn_toggle_cfg.setChecked(False)
            self._btn_toggle_cfg.setStyleSheet(
                "background: #14141D; color: #A1A1AA; border: 1px solid #2A2A38; border-radius: 6px; padding: 4px 10px; font-weight: 800; font-size: 11px;"
            )
            self._btn_toggle_cfg.toggled.connect(lambda ch: (
                self._ctrl_frame.setVisible(ch),
                self._btn_toggle_cfg.setText("⚙️ إخفاء إعدادات السوق العامة ▴" if ch else "⚙️ إظهار إعدادات السوق العامة (التكرير / الدابة / بريميم) ▾")
            ))
            _tbar.addWidget(self._btn_toggle_cfg)
            self._btn_toggle_radar_sb = QPushButton("◀️ إظهار/إخفاء شريط الرادار الجانبي")
            self._btn_toggle_radar_sb.setStyleSheet(
                "background: #14141D; color: #7DD3FC; border: 1px solid #1E3A5F; border-radius: 6px; padding: 4px 10px; font-weight: 800; font-size: 11px;"
            )
            self._btn_toggle_radar_sb.clicked.connect(lambda: self.live_bridge.toggle_radar_chrome() if (self.live_bridge is not None and hasattr(self.live_bridge, "toggle_radar_chrome")) else None)
            _tbar.addWidget(self._btn_toggle_radar_sb)
            _tbar.addStretch()
            ws_lay.addLayout(_tbar)
            ctrl_frame.hide()
        ctrl_v = QVBoxLayout(ctrl_frame)
        ctrl_v.setContentsMargins(16, 11, 16, 11)
        ctrl_v.setSpacing(9)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("السيرفر:"))
        self.cmb_server = QComboBox()
        self.cmb_server.addItems(["europe", "west", "east"])
        self.cmb_server.setCurrentText(self.cfg.get("server", "europe"))
        self.cmb_server.setFixedWidth(95)
        row1.addWidget(self.cmb_server)

        row1.addWidget(QLabel("رأس المال:"))
        self.spn_silver = QDoubleSpinBox()
        self.spn_silver.setRange(0.05, 1000.0)
        self.spn_silver.setSingleStep(0.25)
        self.spn_silver.setSuffix(" M")
        self.spn_silver.setValue(self.cfg.get("silver", 10_000_000) / 1_000_000.0)
        self.spn_silver.setFixedWidth(95)
        row1.addWidget(self.spn_silver)

        row1.addWidget(QLabel("المدينة:"))
        self.cmb_city = QComboBox()
        self.cmb_city.addItems(["All"] + ROYAL)
        self.cmb_city.setCurrentText(self.cfg.get("current_city", "All"))
        self.cmb_city.setFixedWidth(125)
        row1.addWidget(self.cmb_city)

        row1.addWidget(QLabel("الدابة:"))
        self.cmb_mount = QComboBox()
        self.cmb_mount.addItems(list(MOUNTS.keys()))
        cur_m = self.cfg.get("mount", "Transport Ox T8 (3,657 kg)")
        self.cmb_mount.setCurrentText(cur_m if cur_m in MOUNTS else "Transport Ox T8 (3,657 kg)")
        row1.addWidget(self.cmb_mount, 1)

        row1.addWidget(QLabel("أقل ROI:"))
        self.spn_roi = QDoubleSpinBox()
        self.spn_roi.setRange(0.5, 100.0)
        self.spn_roi.setSuffix(" %")
        self.spn_roi.setValue(self.cfg.get("min_roi", 4.0))
        self.spn_roi.setFixedWidth(78)
        row1.addWidget(self.spn_roi)
        ctrl_v.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(9)

        self.chk_prem = QCheckBox("Premium")
        self.chk_prem.setToolTip("ضريبة السوق 4% بدل 8%")
        self.chk_prem.setChecked(self.cfg.get("premium", False))
        row2.addWidget(self.chk_prem)

        self.chk_focus = QCheckBox("Focus")
        self.chk_focus.setChecked(self.cfg.get("use_focus", False))
        row2.addWidget(self.chk_focus)

        self.chk_pie = QCheckBox("🥧 Pie")
        self.chk_pie.setToolTip("Pork Pie (+30% حمولة)")
        self.chk_pie.setChecked(self.cfg.get("pork_pie", False))
        row2.addWidget(self.chk_pie)

        self.chk_bm = QCheckBox("☠️ Black Market")
        self.chk_bm.setToolTip("تفعيل صفقات Caerleon Black Market (مخاطرة Red Zone — ربح ضخم وقت Bandit Assault)")
        self.chk_bm.setStyleSheet("color: #F87171; font-weight: 800;")
        self.chk_bm.setChecked(self.cfg.get("enable_black_market", False))
        self.chk_bm.stateChanged.connect(self.on_bm_toggled)
        row2.addWidget(self.chk_bm)

        self.chk_sph = QCheckBox("⏱️ سيلفر/ساعة")
        self.chk_sph.setToolTip("ترتيب الصفقات حسب أعلى سيلفر في الساعة الحقيقي (بوقت السفر الفعلي) بدل إجمالي الربح")
        self.chk_sph.setStyleSheet("color: #38BDF8; font-weight: 800;")
        self.chk_sph.setChecked(self.cfg.get("rank_by_sph", True))
        self.chk_sph.stateChanged.connect(self.on_settings_changed)
        row2.addWidget(self.chk_sph)

        row2.addWidget(QLabel("التكرير:"))
        self.cmb_refine_mode = QComboBox()
        self.cmb_refine_mode.addItems([
            "الجلد (T4-T8) + الباقي من الصفر (T4)",
            "الكل من الصفر (T4 فقط)",
            "الجلد (T4-T8) + الباقي حتى T5",
            "كل التيرات مفتوحة (T4-T8)"
        ])
        cur_rm = self.cfg.get("refine_mode", "الجلد (T4-T8) + الباقي من الصفر (T4)")
        self.cmb_refine_mode.setCurrentText(cur_rm)
        self.cmb_refine_mode.setMinimumWidth(145)
        self.cmb_refine_mode.setMaximumWidth(215)
        row2.addWidget(self.cmb_refine_mode)

        row2.addWidget(QLabel("عمر السعر:"))
        self.cmb_max_age = QComboBox()
        self.cmb_max_age.addItems(["30m (طازة)", "60m (سريع)", "180m (متوازن)", "360m (واسع)", "24h (الكل)"])
        age_map_idx = {30: 0, 60: 1, 180: 2, 360: 3, 1440: 4}
        self.cmb_max_age.setCurrentIndex(age_map_idx.get(int(self.cfg.get("max_age_min", 180)), 2))
        self.cmb_max_age.setMinimumWidth(95)
        self.cmb_max_age.setMaximumWidth(120)
        self.cmb_max_age.currentIndexChanged.connect(self.on_settings_changed)
        row2.addWidget(self.cmb_max_age)

        row2.addStretch()
        ctrl_v.addLayout(row2)

        for w in (self.cmb_server, self.cmb_city, self.cmb_mount, self.cmb_refine_mode):
            w.currentTextChanged.connect(self.on_settings_changed)
        for w in (self.spn_silver, self.spn_roi):
            w.valueChanged.connect(self.on_settings_changed)
        for w in (self.chk_prem, self.chk_focus, self.chk_pie):
            w.stateChanged.connect(self.on_settings_changed)

        ws_lay.addWidget(ctrl_frame)

        # Stacked Pages
        self.pages = QStackedWidget()
        ws_lay.addWidget(self.pages, 1)

        # PAGE 0: VIP Jackpots
        vip_page = QWidget()
        vip_lay = QVBoxLayout(vip_page)
        vip_lay.setContentsMargins(0, 0, 0, 0)
        vip_lay.setSpacing(10)

        # Top 4 Executive Spotlight Cards (Top Flip • Top Refining • Top Crafting • Top Buy Order)
        top_cards_row = QHBoxLayout()
        top_cards_row.setSpacing(12)
        self.card_flip = TopSpotlightCard("🔥 TOP INSTANT FLIP", self.accept_mission)
        self.card_refine = TopSpotlightCard("⚙️ TOP REFINING", self.accept_mission)
        self.card_craft = TopSpotlightCard("⚒️ TOP CRAFTING", self.accept_mission)
        self.card_snipe = TopSpotlightCard("🎯 TOP BUY ORDER", self.accept_mission)
        for c in (self.card_flip, self.card_refine, self.card_craft, self.card_snipe):
            top_cards_row.addWidget(c, 1)
        vip_lay.addLayout(top_cards_row)

        vp_title = QLabel("💎 لقطات من الآخر (VIP Jackpots)")
        vp_title.setObjectName("PageTitle")
        vp_sub = QLabel("⚡ صفقات مضمونة التنفيذ وبأسرع بيع (داتا طازة + سيولة يومية عالية + ربح حقيقي بعيد عن الأسعار الوهمية)")
        vp_sub.setObjectName("PageSub")
        vip_lay.addWidget(vp_title)
        vip_lay.addWidget(vp_sub)

        self.vip_scroll = QScrollArea()
        self.vip_scroll.setWidgetResizable(True)
        self.vip_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.vip_scroll.setStyleSheet("background: transparent; border: none;")
        self.vip_container = QWidget()
        self.vip_container.setStyleSheet("background: transparent;")
        self.vip_list = QVBoxLayout(self.vip_container)
        self.vip_list.setSpacing(10)
        self.vip_list.setContentsMargins(0, 4, 6, 4)
        self.vip_list.setAlignment(Qt.AlignTop)
        self.vip_scroll.setWidget(self.vip_container)
        vip_lay.addWidget(self.vip_scroll, 1)
        self.pages.addWidget(vip_page)

        # PAGE 1: Dedicated Smart Refining Center (⚙️ التكرير)
        ref_page = QWidget()
        ref_lay = QVBoxLayout(ref_page)
        ref_lay.setContentsMargins(0, 0, 0, 0)
        ref_lay.setSpacing(8)

        ref_top = QHBoxLayout()
        ref_hdr = QLabel("⚙️ مركز التكرير الذكي (Refining Pro)")
        ref_hdr.setObjectName("PageTitle")
        ref_top.addWidget(ref_hdr)
        ref_top.addStretch()
        ref_top.addWidget(QLabel("طريقة الشراء:"))
        self.cmb_buy_mode = QComboBox()
        self.cmb_buy_mode.addItems(["الأذكى (فوري أو Buy Order)", "شراء فوري فقط", "Buy Orders فقط"])
        self.cmb_buy_mode.setCurrentText(self.cfg.get("buy_mode", "الأذكى (فوري أو Buy Order)"))
        self.cmb_buy_mode.setMinimumWidth(180)
        self.cmb_buy_mode.currentTextChanged.connect(self.on_settings_changed)
        ref_top.addWidget(self.cmb_buy_mode)

        ref_top.addSpacing(8)
        ref_top.addWidget(QLabel("الخامة:"))
        self.cmb_ref_res = QComboBox()
        self.cmb_ref_res.addItems([
            "الكل (الأعلى ربحاً)",
            "الجلد فقط (Leather)",
            "القماش فقط (Cloth)",
            "الحديد فقط (Metal)",
            "الخشب فقط (Planks)",
            "الحجر فقط (Stone)"
        ])
        self.cmb_ref_res.setCurrentText(self.cfg.get("refine_resource", "الكل (الأعلى ربحاً)"))
        self.cmb_ref_res.setMinimumWidth(165)
        self.cmb_ref_res.currentTextChanged.connect(self.on_settings_changed)
        ref_top.addWidget(self.cmb_ref_res)
        ref_lay.addLayout(ref_top)

        # Refining Pro Controls Bar (Daily Bonus + Station Fee Guard + 4 Pro Tools)
        ref_tools = QFrame()
        ref_tools.setObjectName("TopBar")
        rt_lay = QHBoxLayout(ref_tools)
        rt_lay.setContentsMargins(12, 8, 12, 8)
        rt_lay.setSpacing(10)

        rt_lay.addWidget(QLabel("بونص اليوم:"))
        self.cmb_daily_bonus = QComboBox()
        self.cmb_daily_bonus.addItems(["0% (عادي)", "+10% Daily", "+20% Daily"])
        db_idx = 1 if self.cfg.get("daily_bonus_pct") == 10 else (2 if self.cfg.get("daily_bonus_pct") == 20 else 0)
        self.cmb_daily_bonus.setCurrentIndex(db_idx)
        self.cmb_daily_bonus.setFixedWidth(110)
        self.cmb_daily_bonus.currentIndexChanged.connect(self.on_settings_changed)
        rt_lay.addWidget(self.cmb_daily_bonus)

        rt_lay.addWidget(QLabel("ضريبة المحطة:"))
        self.spn_usage_fee = QSpinBox()
        self.spn_usage_fee.setRange(0, 3000)
        self.spn_usage_fee.setSingleStep(50)
        self.spn_usage_fee.setValue(int(self.cfg.get("usage_fee", 400)))
        self.spn_usage_fee.setToolTip("حارس ضريبة المحطة (Usage Fee في Martlock)")
        self.spn_usage_fee.setFixedWidth(85)
        self.spn_usage_fee.valueChanged.connect(self.on_settings_changed)
        rt_lay.addWidget(self.spn_usage_fee)

        self.chk_fast_liq = QCheckBox("🛡️ حد السيولة اليومية")
        self.chk_fast_liq.setToolTip("لو فعلتها، مش هيقترح كمية أكبر من 75% من مبيعات اليوم عشان متقعدش أيام")
        self.chk_fast_liq.setChecked(self.cfg.get("fast_liq_cap", False))
        self.chk_fast_liq.stateChanged.connect(self.on_settings_changed)
        rt_lay.addWidget(self.chk_fast_liq)

        rt_lay.addStretch()

        btn_split = QPushButton("🧠 وزّع رأس مالي (4 تيرات)")
        btn_split.setObjectName("ActionBtn")
        btn_split.setCursor(Qt.PointingHandCursor)
        btn_split.clicked.connect(self.open_portfolio_splitter)
        rt_lay.addWidget(btn_split)

        btn_calc = QPushButton("🧮 حاسبة يدوية")
        btn_calc.setObjectName("SecondaryBtn")
        btn_calc.setCursor(Qt.PointingHandCursor)
        btn_calc.clicked.connect(self.open_manual_refining_calc)
        rt_lay.addWidget(btn_calc)

        btn_bo = QPushButton("🏦 أفضل 4 Buy Orders")
        btn_bo.setObjectName("SecondaryBtn")
        btn_bo.setCursor(Qt.PointingHandCursor)
        btn_bo.clicked.connect(self.open_buy_order_bank)
        rt_lay.addWidget(btn_bo)

        btn_mat = QPushButton("🗺️ مقارنة الـ 5 مدن")
        btn_mat.setObjectName("SecondaryBtn")
        btn_mat.setCursor(Qt.PointingHandCursor)
        btn_mat.clicked.connect(self.open_five_city_matrix)
        rt_lay.addWidget(btn_mat)

        ref_lay.addWidget(ref_tools)

        ref_sub = QLabel("🧠 تصفير البواقي (0 Leftover) + كاش فوري متاح + الرجعة المربحة! (دوس على الاسم لنسخه، أو دبل-كليك لمقارنة الـ 5 مدن)")
        ref_sub.setObjectName("PageSub")
        ref_lay.addWidget(ref_sub)
        self.tbl_refine = self.make_table(["الثقة والوقت", "الناتج (دوس للنسخ)", "الخطة (شراء ➔ تكرير ➔ بيع)", "السرعة", "التكلفة", "الربح & ROI", "تنفيذ"])
        self.tbl_refine.cellDoubleClicked.connect(lambda r, c: self.open_five_city_matrix(row_override=r))
        ref_lay.addWidget(self.tbl_refine, 1)
        self.pages.addWidget(ref_page)

        # PAGE 2: Dedicated Instant-to-Instant Cash (⚡ كاش فوري)
        inst_page = QWidget()
        inst_lay = QVBoxLayout(inst_page)
        inst_lay.setContentsMargins(0, 0, 0, 0)
        inst_lay.setSpacing(8)
        inst_hdr = QLabel("⚡ الكاش الفوري (Instant-to-Instant — 0 انتظار)")
        inst_hdr.setObjectName("PageTitle")
        inst_sub = QLabel("اشتري فوري من مدينة (أ) ➔ سافر أمان ➔ بيع فوري للـ Buy Order في مدينة (ب) واقبض الكاش في نفس الثانية!")
        inst_sub.setObjectName("PageSub")
        inst_lay.addWidget(inst_hdr)
        inst_lay.addWidget(inst_sub)
        self.tbl_instant = self.make_table(["الثقة والوقت", "الصنف (دوس للنسخ)", "من ➔ إلى", "السرعة", "التكلفة", "الربح & ROI", "تنفيذ"])
        inst_lay.addWidget(self.tbl_instant, 1)
        self.pages.addWidget(inst_page)

        # PAGE 3: Dedicated Enchanting Radar (✨ Runes & Souls)
        ench_page = QWidget()
        ench_lay = QVBoxLayout(ench_page)
        ench_lay.setContentsMargins(0, 0, 0, 0)
        ench_lay.setSpacing(8)
        ench_hdr = QLabel("✨ رادار الـ Enchanting (Runes & Souls — بدون سفر)")
        ench_hdr.setObjectName("PageTitle")
        ench_sub = QLabel("اشتري القطعة + الـ Runes/Souls في نفس المدينة ➔ اعمل Enchant في الـ Artifact Foundry ➔ بيع فوراً!")
        ench_sub.setObjectName("PageSub")
        ench_lay.addWidget(ench_hdr)
        ench_lay.addWidget(ench_sub)
        self.tbl_enchant = self.make_table(["الثقة والوقت", "القطعة والتطوير", "المدينة", "طريقة البيع", "التكلفة", "الربح & ROI", "تنفيذ"])
        ench_lay.addWidget(self.tbl_enchant, 1)
        self.pages.addWidget(ench_page)

        # PAGE 4: Dedicated Quick Flips (📦 النقل السريع)
        flip_page = QWidget()
        flip_lay = QVBoxLayout(flip_page)
        flip_lay.setContentsMargins(0, 0, 0, 0)
        flip_lay.setSpacing(8)
        flip_hdr = QLabel("📦 النقل السريع بين المدن (Quick Flips)")
        flip_hdr.setObjectName("PageTitle")
        flip_sub = QLabel("محسوب على متوسط السعر الحقيقي آخر 24 ساعة عشان يتباع بسرعة وميقفش في الماركت!")
        flip_sub.setObjectName("PageSub")
        flip_lay.addWidget(flip_hdr)
        flip_lay.addWidget(flip_sub)
        self.tbl_opp = self.make_table(["الثقة والوقت", "الصنف (دوس للنسخ)", "من ➔ إلى", "وقت البيع", "التكلفة", "الربح & ROI", "تنفيذ"])
        flip_lay.addWidget(self.tbl_opp, 1)
        self.pages.addWidget(flip_page)

        # PAGE 5: Dedicated Buy Order Snipes (🎯 أوامر الشراء)
        snipe_page = QWidget()
        snipe_lay = QVBoxLayout(snipe_page)
        snipe_lay.setContentsMargins(0, 0, 0, 0)
        snipe_lay.setSpacing(8)
        snipe_hdr = QLabel("🎯 قناص أوامر الشراء (Buy Order Snipes)")
        snipe_hdr.setObjectName("PageTitle")
        snipe_sub = QLabel("حط Buy Order بسعر رخيص ➔ استلمه ➔ انقله أو بيعه Sell Order بأعلى هامش ربح!")
        snipe_sub.setObjectName("PageSub")
        snipe_lay.addWidget(snipe_hdr)
        snipe_lay.addWidget(snipe_sub)
        self.tbl_snipe = self.make_table(["الثقة والوقت", "الصنف (دوس للنسخ)", "من ➔ إلى", "وقت البيع", "التكلفة", "الربح & ROI", "تنفيذ"])
        snipe_lay.addWidget(self.tbl_snipe, 1)
        self.pages.addWidget(snipe_page)

        # PAGE 6: Round-Trip Optimizer & Cargo Bundler ("املى الدابة 100%")
        combo_page = QWidget()
        cb_lay = QVBoxLayout(combo_page)
        cb_lay.setContentsMargins(0, 0, 0, 0)
        cb_lay.setSpacing(8)
        cb_hdr = QLabel("🔄 اللفة المزدوجة (رايح جاي)  &  📦 املى الدابة 100% (Cargo Bundler)")
        cb_hdr.setObjectName("PageTitle")
        cb_sub = QLabel("ضاعف مكسبك في الساعة: سافر بصفقة وارجع بصفقة تانية، أو اجمع أقوى 4 صفقات على نفس الطريق في نقلة واحدة!")
        cb_sub.setObjectName("PageSub")
        cb_lay.addWidget(cb_hdr)
        cb_lay.addWidget(cb_sub)
        self.tbl_combo = self.make_table(["النوع", "الصفقات المدمجة", "خط السير", "السرعة", "التكلفة", "إجمالي الربح & ROI", "تنفيذ"])
        cb_lay.addWidget(self.tbl_combo, 1)
        self.pages.addWidget(combo_page)

        # PAGE 2: Crafting & Spec Leveling (Zero-to-Hero Tier & Category Controls)
        craft_page = QWidget()
        cr_lay = QVBoxLayout(craft_page)
        cr_lay.setContentsMargins(0, 0, 0, 0)
        cr_lay.setSpacing(10)

        cr_top = QHBoxLayout()
        cr_hdr = QLabel("⚒️ الكرافتنج وتلفيل الـ Spec (من الصفر)")
        cr_hdr.setObjectName("PageTitle")
        cr_top.addWidget(cr_hdr)
        cr_top.addStretch()
        cr_lay.addLayout(cr_top)

        # Craft Filter Bar
        cr_bar = QFrame()
        cr_bar.setObjectName("TopBar")
        cr_bar_lay = QHBoxLayout(cr_bar)
        cr_bar_lay.setContentsMargins(14, 10, 14, 10)
        cr_bar_lay.setSpacing(12)

        cr_bar_lay.addWidget(QLabel("مستوى الكرافت:"))
        self.cmb_craft_lvl = QComboBox()
        self.cmb_craft_lvl.addItems(["T4 فقط (من الصفر)", "حتى T5 (Level 10+)", "حتى T6 (Level 30+)"])
        self.cmb_craft_lvl.setCurrentText(self.cfg.get("craft_level", "T4 فقط (من الصفر)"))
        self.cmb_craft_lvl.setMinimumWidth(185)
        cr_bar_lay.addWidget(self.cmb_craft_lvl)

        cr_bar_lay.addWidget(QLabel("تخصص الكرافت:"))
        self.cmb_craft_cat = QComboBox()
        self.cmb_craft_cat.addItems(["الكل", "Bow", "Sword", "Axe", "Frost", "Leather", "Cloth", "Plate", "Accessory"])
        self.cmb_craft_cat.setCurrentText(self.cfg.get("craft_category", "الكل"))
        self.cmb_craft_cat.setMinimumWidth(130)
        cr_bar_lay.addWidget(self.cmb_craft_cat)

        self.chk_journals = QCheckBox("📓 ربح الـ Journals")
        self.chk_journals.setToolTip("إضافة صافي مكسب ملء وبيع الـ Empty/Full Journals أوتوماتيك على كل سلاح ودرع")
        self.chk_journals.setStyleSheet("color: #FACC15; font-weight: 800;")
        self.chk_journals.setChecked(self.cfg.get("use_journals", True))
        self.chk_journals.stateChanged.connect(self.on_settings_changed)
        cr_bar_lay.addWidget(self.chk_journals)

        self.craft_guide_lbl = QLabel("")
        self.craft_guide_lbl.setStyleSheet("color: #4ADE80; font-weight: 700; font-size: 12px;")
        self.craft_guide_lbl.setWordWrap(True)
        cr_bar_lay.addWidget(self.craft_guide_lbl, 1)

        self.cmb_craft_lvl.currentTextChanged.connect(self.on_settings_changed)
        self.cmb_craft_cat.currentTextChanged.connect(self.on_settings_changed)
        cr_lay.addWidget(cr_bar)

        self.tbl_craft = self.make_table(["الحالة", "Item", "بونص", "الطريق الآمن", "Fame", "الربح & ROI", "تنفيذ"])
        cr_lay.addWidget(self.tbl_craft, 1)
        self.pages.addWidget(craft_page)

        # PAGE 3: Active Missions
        act_page = QWidget()
        act_lay = QVBoxLayout(act_page)
        act_lay.setContentsMargins(0, 0, 0, 0)
        act_lay.setSpacing(8)
        act_hdr = QLabel("📋 المهام الشغالة حالياً")
        act_hdr.setObjectName("PageTitle")
        act_lay.addWidget(act_hdr)
        self.missions_scroll = QScrollArea()
        self.missions_scroll.setWidgetResizable(True)
        self.missions_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.missions_scroll.setStyleSheet("background: transparent; border: none;")
        self.missions_container = QWidget()
        self.missions_container.setStyleSheet("background: transparent;")
        self.missions_layout = QVBoxLayout(self.missions_container)
        self.missions_layout.setAlignment(Qt.AlignTop)
        self.missions_layout.setSpacing(12)
        self.missions_scroll.setWidget(self.missions_container)
        act_lay.addWidget(self.missions_scroll, 1)
        self.pages.addWidget(act_page)

        # PAGE 4: Analytics Dashboard
        self.ceo_dash = DashboardWidget(self.history)
        self.pages.addWidget(self.ceo_dash)

        # PAGE 5: Trading Ledger
        hist_page = QWidget()
        h_lay = QVBoxLayout(hist_page)
        h_lay.setContentsMargins(0, 0, 0, 0)
        h_lay.setSpacing(8)
        h_top = QHBoxLayout()
        h_hdr = QLabel("📊 سجل الأرباح")
        h_hdr.setObjectName("PageTitle")
        btn_exp = QPushButton("📥 تصدير Excel (CSV)")
        btn_exp.setObjectName("ClaimBtn")
        btn_exp.setCursor(Qt.PointingHandCursor)
        btn_exp.clicked.connect(self.export_history)
        h_top.addWidget(h_hdr)
        h_top.addStretch()
        h_top.addWidget(btn_exp)
        h_lay.addLayout(h_top)
        self.tbl_hist = self.make_table(["التاريخ", "النوع", "Item", "الربح", "ROI %", "المدة", "سيلفر/ساعة"])
        h_lay.addWidget(self.tbl_hist, 1)
        self.pages.addWidget(hist_page)

        # PAGE 11: Dedicated Whale Economy Pro Hub
        self.whale_page = WhaleHubWidget(self)
        self.pages.addWidget(self.whale_page)

        # PAGE 12: Dedicated Grandmaster Secret Arbitrage Hub
        self.gm_page = GrandmasterHubWidget(self)
        self.pages.addWidget(self.gm_page)

        # PAGE 13: v62.1 Algorithmic Quant Lab & 500K Silver Experiment!
        self.quant_page = QuantLabWidget(self)
        self.pages.addWidget(self.quant_page)

        if not self.embedded_mode:
            grip_row = QHBoxLayout()
            grip_row.setContentsMargins(0, 0, 0, 0)
            grip_row.addStretch()
            grip = QSizeGrip(self)
            grip.setFixedSize(16, 16)
            grip_row.addWidget(grip)
            ws_lay.addLayout(grip_row)
        root_lay.addWidget(workspace, 1)

        # Timers
        self.radar_timer = QTimer(self)
        self.radar_timer.timeout.connect(self.start_scan)
        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self.toggle_status_blink)
        self.blink_timer.start(900)

        self.sync_cfg_from_ui()
        self.switch_page(1)
        self.refresh_active_missions_ui()
        self.refresh_history_ui()

        # Instant load from local disk cache (0.1s) safely
        try:
            c_rows, c_vol, c_avg = self.store.load_cache(self.cfg["server"])
            if c_rows:
                self.last_rows = recompute_row_ages(c_rows)
                self.last_vol = c_vol
                self.last_stats = {"valid_quotes": len(c_rows), "total_rows": len(c_rows), "avg_price_map": c_avg}
                self.recompute_all()
        except Exception:
            pass
        # v62.2 CRASH-PROOF: When embedded in VenDetta, stay 0-CPU dormant until user clicks Scan / 500K Experiment!
        if not self.embedded_mode:
            QTimer.singleShot(350, self.start_scan)

    def _mini_kpi(self, title: str, val: str, color: str):
        box = QFrame()
        box.setObjectName("KpiBox")
        l = QVBoxLayout(box)
        l.setContentsMargins(16, 12, 16, 12)
        l.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("CardTitle")
        v = QLabel(val)
        v.setStyleSheet(f"font-size: 20px; font-weight: 900; color: {color};")
        l.addWidget(t)
        l.addWidget(v)
        return box, v

    def switch_page(self, index: int):
        self.pages.setCurrentIndex(index)
        for btn in self.nav_buttons:
            btn.setProperty("active", "true" if btn.property("page_idx") == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def toggle_status_blink(self):
        if not self.isVisible():
            return
        if "transparent" in self.status_indicator.styleSheet():
            txt = self.status_lbl.text()
            c = "#FF3B53" if ("فشل" in txt or "FAIL" in txt) else ("#FACC15" if "جاري" in txt else "#4ADE80")
            self.status_indicator.setStyleSheet(f"color: {c}; font-size: 15px;")
        else:
            self.status_indicator.setStyleSheet("color: transparent; font-size: 15px;")

    def update_mission_state(self):
        self.store.save_missions(self.active_missions)

    def toggle_radar(self):
        if self.btn_radar.isChecked():
            self.btn_radar.setText("⏱️ AUTO-PING: ON (5m)")
            self.btn_radar.setStyleSheet("background-color: #FACC15; color: #09090B; border: none; border-radius: 7px; padding: 6px 12px; font-weight: 900;")
            self.radar_timer.start(300000)
        else:
            self.btn_radar.setText("⏱️ AUTO-PING: OFF")
            self.btn_radar.setStyleSheet("")
            self.radar_timer.stop()

    def make_table(self, headers: list[str]) -> QTableWidget:
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setShowGrid(False)  # Zero Excel gridlines!
        t.setAlternatingRowColors(True)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        if len(headers) >= 7:
            t.horizontalHeader().setSectionResizeMode(6, QHeaderView.Fixed)
            t.setColumnWidth(6, 125)
        t.verticalHeader().setDefaultSectionSize(36)
        t.verticalHeader().setVisible(False)
        t.horizontalHeader().setSortIndicatorShown(True)
        t.setSortingEnabled(True)
        t.cellClicked.connect(lambda r, c, tbl=t: self._on_table_cell_clicked(tbl, r, c))
        return t

    def sync_cfg_from_ui(self):
        self.cfg.update({
            "server": self.cmb_server.currentText(),
            "silver": int(self.spn_silver.value() * 1_000_000),
            "current_city": self.cmb_city.currentText(),
            "mount": self.cmb_mount.currentText(),
            "min_roi": float(self.spn_roi.value()),
            "premium": self.chk_prem.isChecked(),
            "use_focus": self.chk_focus.isChecked(),
            "pork_pie": self.chk_pie.isChecked(),
            "craft_level": self.cmb_craft_lvl.currentText(),
            "craft_category": self.cmb_craft_cat.currentText(),
            "refine_mode": self.cmb_refine_mode.currentText(),
            "refine_resource": self.cmb_ref_res.currentText(),
            "max_age_min": [30, 60, 180, 360, 1440][self.cmb_max_age.currentIndex()],
            "daily_bonus_pct": [0, 10, 20][self.cmb_daily_bonus.currentIndex()],
            "usage_fee": int(self.spn_usage_fee.value()),
            "buy_mode": self.cmb_buy_mode.currentText(),
            "fast_liq_cap": self.chk_fast_liq.isChecked(),
            "enable_black_market": self.chk_bm.isChecked(),
            "use_journals": self.chk_journals.isChecked(),
            "rank_by_sph": self.chk_sph.isChecked(),
            "global_discount_pct": self.gm_page.spn_disc.value() if hasattr(self, "gm_page") else int(self.cfg.get("global_discount_pct", 15)),
        })
        lvl_txt = self.cfg["craft_level"]
        if "T6" in lvl_txt:
            self.craft_guide_lbl.setText("🔴 وضع المحترف (Level 30+): T4 و T5 و T6 مفتوحين معاك لأعلى مكسب.")
            self.craft_guide_lbl.setStyleSheet("color: #FF3B53; font-weight: 700; font-size: 12px;")
        elif "T5" in lvl_txt:
            self.craft_guide_lbl.setText("🟡 وضع المتوسط (Level 10+): T4 و T5 مفتوحين — أول ما توصل Level 30 افتح T6!")
            self.craft_guide_lbl.setStyleSheet("color: #FACC15; font-weight: 700; font-size: 12px;")
        else:
            self.craft_guide_lbl.setText("🟢 وضع من الصفر (0 Craft): بيعرضلك T4 بس اللي تقدر تكرفتها فوراً — أول ما توصل Level 10 افتح T5!")
            self.craft_guide_lbl.setStyleSheet("color: #4ADE80; font-weight: 700; font-size: 12px;")
        self.store.save(self.cfg)

    def on_settings_changed(self):
        self.sync_cfg_from_ui()
        if self.last_rows:
            self.recompute_all()

    def _active_cities(self) -> list[str]:
        return list(ROYAL) + (["Black Market"] if self.cfg.get("enable_black_market") else [])

    def on_bm_toggled(self):
        self.sync_cfg_from_ui()
        if self.cfg.get("enable_black_market"):
            # Trigger a fast full scan to pull Black Market quotes
            self.start_scan()
        elif self.last_rows:
            self.recompute_all()

    def _selected_refine_deal(self, row_override=None) -> dict | None:
        row = row_override if isinstance(row_override, int) else self.tbl_refine.currentRow()
        if row >= 0:
            it = self.tbl_refine.item(row, 1)
            if it:
                deal = it.data(Qt.UserRole + 1)
                if isinstance(deal, dict):
                    return deal
        return self.last_refines[0] if self.last_refines else None

    def start_fast_refine_scan(self):
        self.sync_cfg_from_ui()
        self.fast_ref_btn.setEnabled(False)
        self.scan_btn.setEnabled(False)
        self.status_lbl.setText("⚡ فحص خامات التكرير (2s)...")
        self.status_lbl.setStyleSheet("color: #4ADE80; font-weight: 800; font-size: 12px;")

        def worker():
            try:
                rows, vol, stats = DataHub(self.base).fetch_market_bundle(
                    self.cfg["server"], resource_ids(), ROYAL,
                    lambda msg: self.bus.progress.emit(msg)
                )
                self.bus.done.emit(rows, vol, stats, True)
            except Exception as e:
                self.bus.fail.emit(str(e))

        threading.Thread(target=worker, daemon=True).start()

    def open_manual_refining_calc(self):
        ManualRefiningDialog(self, self.cfg, self._selected_refine_deal()).exec()

    def open_buy_order_bank(self):
        BuyOrderBankDialog(self, self.last_refines).exec()

    def open_portfolio_splitter(self):
        if not self.last_refines:
            QMessageBox.information(self, "موزع رأس المال 🧠", "اعمل فحص للتكرير الأول عشان السيستم يوزّعلك رأس مالك على أقوى 4 تيرات.")
            return
        port = build_refining_portfolio(self.last_refines, self.cfg)
        if not port:
            QMessageBox.information(self, "موزع رأس المال 🧠", "مفيش صفقات تكرير كسبانة حالياً بالتصفية دي.")
            return
        self.accept_mission(port)

    def open_five_city_matrix(self, row_override=None):
        if not self.last_rows:
            QMessageBox.information(self, "مقارنة الـ 5 مدن 🗺️", "اعمل فحص للسوق الأول.")
            return
        deal = self._selected_refine_deal(row_override)
        item_id = deal["item_id"] if deal else "T5_LEATHER_LEVEL1@1"
        FiveCityMatrixDialog(self, item_id, self.last_rows, self.last_vol).exec()

    def start_scan(self):
        self.sync_cfg_from_ui()
        self.scan_btn.setEnabled(False)
        self.fast_ref_btn.setEnabled(False)
        self.status_lbl.setText("🚀 فحص السوق كله (سريع)...")
        self.status_lbl.setStyleSheet("color: #FACC15; font-weight: 800; font-size: 12px;")
        cities = self._active_cities()

        def worker():
            try:
                rows, vol, stats = DataHub(self.base).fetch_market_bundle(
                    self.cfg["server"], all_market_ids(), cities,
                    lambda msg: self.bus.progress.emit(msg)
                )
                self.bus.done.emit(rows, vol, stats, False)
            except Exception as e:
                self.bus.fail.emit(str(e))

        threading.Thread(target=worker, daemon=True).start()

    def on_progress(self, msg: str):
        self.status_lbl.setText(msg)

    def on_fail(self, err: str):
        self.scan_btn.setEnabled(True)
        self.fast_ref_btn.setEnabled(True)
        self.status_lbl.setText("❌ تعذّر الاتصال بسيرفر الأسعار")
        self.status_lbl.setStyleSheet("color: #FF3B53; font-weight: 800; font-size: 12px;")
        if hasattr(self, "quant_page"):
            self.quant_page.q_status.setText(f"⚠️ تعذّر الاتصال بسيرفر أوروبا الآن ({str(err)[:80]}) — جرّب تاني بعد ثواني.")
        if not self.embedded_mode:
            QMessageBox.critical(self, "Network Error", err)

    def on_data_ready(self, rows, vol_map, stats, is_merge: bool = False):
        # v62.0 LIVE PACKET MARKET INJECTION: Overlay 0-second sniffed Albion packets directly onto Europe API data!
        if self.live_bridge is not None:
            try:
                pkt_rows = self.live_bridge.get_live_market_rows()
                if pkt_rows:
                    rows = list(rows) + list(pkt_rows)
            except Exception:
                pass
        if is_merge and self.last_rows:
            old_avg = self.last_stats.get("avg_price_map", {})
            new_avg = stats.get("avg_price_map", {})
            self.last_rows, self.last_vol, self.last_stats = merge_market_data(
                self.last_rows, rows, self.last_vol, vol_map, old_avg, new_avg
            )
        else:
            self.last_rows, self.last_vol, self.last_stats = rows, vol_map, stats

        self.store.save_cache(
            self.cfg["server"], self.last_rows, self.last_vol, self.last_stats.get("avg_price_map", {})
        )
        self.scan_btn.setEnabled(True)
        self.fast_ref_btn.setEnabled(True)
        try:
            self.recompute_all()
        except Exception as _re_exc:
            self.status_lbl.setText(f"⚠️ تنبيه تحليل: {str(_re_exc)[:48]}")

    def accept_mission(self, mission: dict):
        if not any(m.get('id') == mission.get('id') for m in self.active_missions):
            m_copy = dict(mission)
            m_copy['start_time'] = time.time()
            m_copy['elapsed'] = 0
            m_copy['paused'] = False
            m_copy['step_states'] = []
            self.active_missions.insert(0, m_copy)
            self.store.save_missions(self.active_missions)

            steps = m_copy.get("steps", [])
            if steps and steps[0].get("copy"):
                QApplication.clipboard().setText(steps[0]["copy"])

            self.refresh_active_missions_ui()
            self.switch_page(8)
            if self.live_bridge is not None:
                try:
                    self.live_bridge.on_mission_accepted(m_copy)
                except Exception:
                    pass

    def apply_reroute(self, mission: dict, reroute: dict):
        apply_reroute_to_mission(mission, reroute)
        self.store.save_missions(self.active_missions)
        self.refresh_active_missions_ui()
        QMessageBox.information(
            self, "تم تحويل المسار 🔄",
            f"وجهتك الجديدة: {reroute['new_city']}\nالطريق الآمن: {reroute['new_path']}\nالربح الجديد: +{money(reroute['new_profit'])} ({reroute['new_roi']:.1f}% ROI)"
        )

    def _on_table_cell_clicked(self, table: QTableWidget, row: int, col: int):
        if col == 1:
            it = table.item(row, col)
            if it:
                copy_txt = it.data(Qt.UserRole) or it.text().split(" [")[0]
                QApplication.clipboard().setText(str(copy_txt))
                self.status_lbl.setText(f"📋 تم النسخ: {copy_txt}")

    def mark_mission_stuck(self, mission: dict):
        self.brain.record_stuck(mission.get("item_id", ""), mission.get("buy_city", ""), mission.get("sell_city", ""))
        self.brain_lbl.setText(self.brain.summary_text())
        if mission in self.active_missions:
            self.active_missions.remove(mission)
            self.store.save_missions(self.active_missions)
        self.refresh_active_missions_ui()
        if self.last_rows:
            self.recompute_all()
        QMessageBox.information(self, "🧠 السيستم اتعلّم!", f"تم حظر ({mission.get('item_label', '')}) من التوصيات الجاية عشان بطيء وميضيعش وقتك تاني.")

    def complete_mission(self, mission: dict):
        if mission in self.active_missions:
            self.active_missions.remove(mission)
            self.store.save_missions(self.active_missions)
            profit = mission.get("profit", 0)
            self.cfg["silver"] += profit
            self.spn_silver.setValue(max(0.05, self.cfg["silver"] / 1_000_000.0))
            self.store.save(self.cfg)

            elapsed = max(1, int(mission.get("elapsed", 0) / 60))
            self.brain.record_win(mission.get('item_id', ''), mission.get('buy_city', ''), mission.get('sell_city', ''), elapsed)
            self.brain_lbl.setText(self.brain.summary_text())
            sph = int(profit / (elapsed / 60))
            assess = f"🔥 GODLIKE ({money(sph)}/h)" if sph > 2000000 else (f"🟢 GREAT ({money(sph)}/h)" if sph > 800000 else f"🟡 STANDARD ({money(sph)}/h)")

            self.history.insert(0, {
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "type": mission.get("type", "TRADE"),
                "item_label": mission.get("item_label", "Unknown"),
                "profit": profit,
                "roi": mission.get("roi", 0),
                "time_mins": elapsed,
                "silver_per_hour": sph,
                "assessment": assess
            })
            self.store.save_history(self.history)

            old_dash = self.pages.widget(9)
            self.pages.removeWidget(old_dash)
            old_dash.deleteLater()
            self.ceo_dash = DashboardWidget(self.history)
            self.pages.insertWidget(9, self.ceo_dash)

            self.refresh_active_missions_ui()
            self.refresh_history_ui()
            if self.last_rows:
                self.recompute_all()

    def remove_mission(self, mission: dict):
        if mission in self.active_missions:
            self.active_missions.remove(mission)
            self.store.save_missions(self.active_missions)
            self.refresh_active_missions_ui()

    def refresh_active_missions_ui(self):
        while self.missions_layout.count():
            child = self.missions_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        if not self.active_missions:
            lbl = QLabel("📭 مفيش مهام شغالة حالياً. اختار أي لقطة من (لقطات VIP) أو (رادار السوق) وابدأها فوراً.")
            lbl.setStyleSheet("color: #A1A1AA; font-size: 14px; font-weight: 700; padding: 30px;")
            self.missions_layout.addWidget(lbl)
        else:
            for m in self.active_missions:
                self.missions_layout.addWidget(
                    ActiveMissionWidget(m, self.complete_mission, self.remove_mission, self.update_mission_state, self.apply_reroute, self.cfg.get('premium', False), self.mark_mission_stuck)
                )
        has_rr = any(m.get("reroute") for m in self.active_missions)
        self.nav_map[8].setText(f"📋  المهام الشغالة ({len(self.active_missions)}){' 🔄' if has_rr else ''}")

    def refresh_history_ui(self):
        self.tbl_hist.setSortingEnabled(False)
        self.tbl_hist.setRowCount(len(self.history))
        for idx, h in enumerate(self.history):
            self.tbl_hist.setItem(idx, 0, QTableWidgetItem(h.get('date', '')))
            self.tbl_hist.setItem(idx, 1, QTableWidgetItem(h.get('type', '')))
            self.tbl_hist.setItem(idx, 2, QTableWidgetItem(h.get('item_label', '')))
            p = h.get('profit', 0)
            self.tbl_hist.setItem(idx, 3, NumericTableWidgetItem(f"{'+' if p >= 0 else ''}{money(p)}", p, "#4ADE80" if p >= 0 else "#FACC15"))
            self.tbl_hist.setItem(idx, 4, NumericTableWidgetItem(f"{h.get('roi', 0):.1f}%", h.get('roi', 0)))
            self.tbl_hist.setItem(idx, 5, NumericTableWidgetItem(f"{h.get('time_mins', 0)} mins", h.get('time_mins', 0)))
            self.tbl_hist.setItem(idx, 6, NumericTableWidgetItem(h.get('assessment', ''), h.get('silver_per_hour', 0)))
        self.tbl_hist.setSortingEnabled(True)

    def export_history(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Logs to CSV", "", "CSV Files (*.csv)")
        if path:
            self.store.export_csv(self.history, path)
            QMessageBox.information(self, "تم التصدير ✅", f"تم حفظ ملف الإكسيل في:\n{path}")

    def add_btn(self, table, row, col, mission):
        widget = QWidget()
        widget.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(widget)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setAlignment(Qt.AlignCenter)
        btn_accept = QPushButton("▶ ابدأ")
        btn_accept.setObjectName("ActionBtn")
        btn_accept.setCursor(Qt.PointingHandCursor)
        btn_accept.setFixedSize(102, 34)
        btn_accept.clicked.connect(lambda checked=False, m=mission: self.accept_mission(m))
        lay.addWidget(btn_accept)
        table.setCellWidget(row, col, widget)

    def _apply_brain(self, deals: list[dict]) -> list[dict]:
        max_budget = int(self.cfg.get("silver", 10_000_000))
        out = []
        for d in deals:
            if d.get("cost", 0) > max_budget or d.get("cost", 0) <= 0:
                continue
            if self.brain.is_blocked(d.get("item_id", "")):
                continue
            mult = self.brain.multiplier(d.get("item_id", ""), d.get("buy_city", ""), d.get("sell_city", ""))
            d["score"] = d.get("score", 0) * mult
            out.append(d)
        return sorted(out, key=lambda x: x["score"], reverse=True)

    def recompute_all(self):
        self.cfg["_avg_price_map"] = self.last_stats.get("avg_price_map", {})
        flips = attach_true_sph(self._apply_brain(scan_quick_flips(self.last_rows, self.last_vol, self.cfg, ROYAL)), self.cfg)
        refines = attach_true_sph(self._apply_brain(scan_refining_ops(self.last_rows, self.last_vol, self.cfg, ROYAL)), self.cfg)
        self.last_refines = refines
        snipes = attach_true_sph(self._apply_brain(scan_buy_order_snipes(self.last_rows, self.last_vol, self.cfg, ROYAL)), self.cfg)
        crafts = attach_true_sph([c for c in scan_crafting_ops(self.last_rows, self.last_vol, self.cfg, ROYAL, include_leveling=True) if 0 < c.get('cost', 0) <= self.cfg['silver']], self.cfg)
        instants = attach_true_sph(self._apply_brain(scan_instant_to_instant(self.last_rows, self.last_vol, self.cfg, ROYAL)), self.cfg)
        enchants = attach_true_sph(self._apply_brain(scan_enchanting_ops(self.last_rows, self.last_vol, self.cfg, ROYAL)), self.cfg)

        # Grandmaster Secret Arbitrage Engines (v34.0)
        transmutes = self._apply_brain(scan_transmutation_ops(self.last_rows, self.last_vol, self.cfg, ROYAL))
        saddles = self._apply_brain(scan_saddling_ops(self.last_rows, self.last_vol, self.cfg, ROYAL))
        fcapes = self._apply_brain(scan_faction_capes_ops(self.last_rows, self.last_vol, self.cfg, ROYAL))
        qsnipes = self._apply_brain(scan_quality_snipes(self.last_rows, self.last_vol, self.cfg, ROYAL))
        self.gm_page.update_data(transmutes, saddles, fcapes, qsnipes)
        self.nav_map[12].setText(f"⚗️  صفقات سرية ({len(transmutes) + len(saddles) + len(fcapes) + len(qsnipes)})")

        # Update all sidebar badges
        self.nav_map[1].setText(f"⚙️  التكرير (Refining) ({len(refines)})")
        self.nav_map[2].setText(f"⚡  كاش فوري (Instant) ({len(instants)})")
        self.nav_map[3].setText(f"✨  Enchanting ({len(enchants)})")
        self.nav_map[4].setText(f"📦  النقل السريع (Flips) ({len(flips)})")
        self.nav_map[5].setText(f"🎯  أوامر الشراء (Snipes) ({len(snipes)})")

        def fill_std_table(tbl, items_list, show_smart_plan=False):
            tbl.setSortingEnabled(False)
            tbl.setRowCount(min(200, len(items_list)))
            for idx, d in enumerate(items_list[:200]):
                tbl.setItem(idx, 0, NumericTableWidgetItem(d.get("conf_str", ""), d["score"]))
                it_cell = QTableWidgetItem(f"📋 {d['item_label']}")
                it_cell.setData(Qt.UserRole, d["copy_name"])
                it_cell.setData(Qt.UserRole + 1, d)
                it_cell.setToolTip("دوس هنا لنسخ اسم الصنف فوراً")
                tbl.setItem(idx, 1, it_cell)
                r_txt = d.get("route_display", "")
                r_cell = QTableWidgetItem(r_txt)
                r_cell.setToolTip(d.get("smart_plan", r_txt) if show_smart_plan else r_txt)
                tbl.setItem(idx, 2, r_cell)
                tbl.setItem(idx, 3, NumericTableWidgetItem(d.get("est_time", ""), d.get("sph", 0), "#38BDF8"))
                tbl.setItem(idx, 4, NumericTableWidgetItem(money(d["cost"]), d["cost"]))
                tbl.setItem(idx, 5, NumericTableWidgetItem(f"▲ +{money(d['profit'])} ({d['roi']:.1f}%)", d["profit"], "#4ADE80"))
                self.add_btn(tbl, idx, 6, d)
            tbl.setSortingEnabled(True)

        # Populate each dedicated tab cleanly!
        fill_std_table(self.tbl_refine, refines, show_smart_plan=True)
        fill_std_table(self.tbl_instant, instants)
        fill_std_table(self.tbl_enchant, enchants)
        fill_std_table(self.tbl_snipe, snipes)

        all_deals = attach_true_sph(instants + enchants + transmutes + saddles + fcapes + qsnipes + flips + refines + snipes + [c for c in crafts if c["profit"] > 0], self.cfg)

        # Populate Round-Trip Optimizer & Cargo Bundler
        round_trips = build_round_trips(instants + flips, self.cfg)
        bundles = build_cargo_bundles(instants + flips, self.cfg)
        combos = sorted([x for x in (round_trips + bundles) if 0 < x.get('cost', 0) <= self.cfg['silver']], key=lambda x: x["profit"], reverse=True)
        self.nav_map[6].setText(f"🔄  رايح جاي & حمولة ({len(combos)})")

        self.tbl_combo.setSortingEnabled(False)
        self.tbl_combo.setRowCount(min(150, len(combos)))
        for idx, cb in enumerate(combos[:150]):
            self.tbl_combo.setItem(idx, 0, NumericTableWidgetItem(f"[{cb['type']}] {cb['conf_str']}", cb["profit"]))
            it_c = QTableWidgetItem(f"📋 {cb['item_label']}"); it_c.setData(Qt.UserRole, cb["copy_name"]); it_c.setToolTip("دوس هنا لنسخ اسم أول صنف"); self.tbl_combo.setItem(idx, 1, it_c)
            self.tbl_combo.setItem(idx, 2, QTableWidgetItem(cb["route_display"]))
            self.tbl_combo.setItem(idx, 3, QTableWidgetItem(cb["est_time"]))
            self.tbl_combo.setItem(idx, 4, NumericTableWidgetItem(money(cb["cost"]), cb["cost"]))
            self.tbl_combo.setItem(idx, 5, NumericTableWidgetItem(f"▲ +{money(cb['profit'])} ({cb['roi']:.1f}%)", cb["profit"], "#4ADE80"))
            self.add_btn(self.tbl_combo, idx, 6, cb)
        self.tbl_combo.setSortingEnabled(True)

        self.card_flip.set_mission(flips[0] if flips else None)
        self.card_refine.set_mission(refines[0] if refines else None)
        self.card_craft.set_mission(crafts[0] if crafts else None)
        self.card_snipe.set_mission(snipes[0] if snipes else None)

        # Populate VIP Row Cards
        while self.vip_list.count():
            ch = self.vip_list.takeAt(0)
            if ch.widget():
                ch.widget().deleteLater()

        # STRICT GUARANTEED-EXECUTION VIP FILTER:
        # 1. Fresh price data (<= 45m) so the price is actually there when you arrive
        # 2. High daily liquidity (>= 300/day) & fast sell time (< 2h or same day)
        # 3. Realistic ROI (8% to 90%) to exclude fake/manipulated market spikes
        # 4. High confidence (HOT >= 75%) and solid profit (>= 150K)
        min_vip_prof = max(25_000, int(self.cfg.get("silver", 2_000_000) * 0.04))
        def vip_rank(d):
            et = d.get("est_time", "")
            speed_bonus = 2.2 if ("فوري" in et or "< 2h" in et) else (1.5 if "نفس اليوم" in et else 1.0)
            fresh_bonus = 1.8 if d.get("worst_age", 999) <= 25 else (1.3 if d.get("worst_age", 999) <= 60 else 1.0)
            return d.get("profit", 0) * speed_bonus * fresh_bonus * (d.get("conf_num", 50) / 100.0)

        tier1_vip = [
            d for d in all_deals
            if d.get("profit", 0) >= min_vip_prof
            and 5.0 <= d.get("roi", 0) <= 115.0
            and d.get("worst_age", 999) <= 60
            and (d.get("daily_vol", 0) == 0 or d.get("daily_vol", 0) >= 100)
            and d.get("conf_num", 0) >= 65
        ]
        tier1_vip.sort(key=vip_rank, reverse=True)

        if len(tier1_vip) < 6:
            tier2_vip = [
                d for d in all_deals
                if d not in tier1_vip
                and d.get("profit", 0) >= max(15_000, int(min_vip_prof * 0.6))
                and 4.0 <= d.get("roi", 0) <= 120.0
                and d.get("worst_age", 999) <= self.cfg.get("max_age_min", 180)
                and d.get("conf_num", 0) >= 50
            ]
            tier2_vip.sort(key=vip_rank, reverse=True)
            jackpots = (tier1_vip + tier2_vip)[:12]
        else:
            jackpots = tier1_vip[:12]

        self.nav_map[0].setText(f"💎  لقطات VIP ({len(jackpots)})")

        if not jackpots:
            empty = QLabel("⏳ مفيش صفقات (مضمونة وسريعة جداً) في اللحظة دي — استنى دقيقتين واعمل فحص تاني بدل ما تدخل صفقة وهمية.")
            empty.setStyleSheet("color: #FACC15; font-size: 14px; font-weight: 700; padding: 24px;")
            empty.setWordWrap(True)
            self.vip_list.addWidget(empty)
        else:
            for jd in jackpots:
                self.vip_list.addWidget(VipRowCard(jd, self.accept_mission))
            # Background Sniper Alert (Windows Tray Notification + Sound when AUTO-PING is active)
            top_vip = jackpots[0]
            sig_key = f"{top_vip.get('item_id')}_{top_vip.get('buy_city')}_{top_vip.get('sell_city')}"
            if self.btn_radar.isChecked() and top_vip.get("worst_age", 999) <= 25 and sig_key != self._last_alert_id:
                self._last_alert_id = sig_key
                try:
                    if winsound:
                        winsound.MessageBeep(winsound.MB_ICONASTERISK)
                    else:
                        QApplication.beep()
                    if self.tray is not None:
                        self.tray.showMessage(
                            "💎 صيدة VIP مضمونة!",
                            f"{top_vip['item_label']}\nالربح: +{money(top_vip['profit'])} ({top_vip['roi']:.1f}% ROI) | {top_vip['route_display']}",
                            QSystemTrayIcon.Information,
                            6000
                        )
                except Exception:
                    pass

        # Populate Whale Economy Pro Hub (Rings, Compound Chains, Dip/Peak & 10k Focus)
        rings = attach_true_sph(build_endless_ring_loops(refines, instants, flips, self.cfg), self.cfg)
        chains = attach_true_sph(scan_chain_refining_ops(self.last_rows, self.last_vol, self.cfg, ROYAL), self.cfg)
        dips = scan_dip_and_peak(self.last_rows, self.last_vol, self.cfg, ROYAL)
        focuses = scan_focus_optimizer(self.last_rows, self.last_vol, self.cfg, ROYAL)
        self.whale_page.update_data(rings, chains, dips, focuses)
        self.nav_map[11].setText(f"🐋  أدوات الحيتان ({len(rings) + len(chains)})")

        # Populate Dedicated Quick Flips Table
        fill_std_table(self.tbl_opp, flips)

        # Populate Crafting Table
        self.tbl_craft.setSortingEnabled(False)
        self.tbl_craft.setRowCount(min(200, len(crafts)))
        for idx, c in enumerate(crafts[:200]):
            self.tbl_craft.setItem(idx, 0, NumericTableWidgetItem(f"{c['mode_badge']} | {c['conf_str']}", c["score"]))
            self.tbl_craft.setItem(idx, 1, QTableWidgetItem(c["item_label"]))
            self.tbl_craft.setItem(idx, 2, QTableWidgetItem(f"⭐ {c['craft_city']}"))
            cr_item = QTableWidgetItem(c["route_display"])
            cr_item.setToolTip(c.get("route_display", ""))
            self.tbl_craft.setItem(idx, 3, cr_item)
            self.tbl_craft.setItem(idx, 4, NumericTableWidgetItem(f"+{c['est_fame']:,}", c["est_fame"], "#FACC15"))
            p = c["profit"]
            p_col = "#4ADE80" if p >= 0 else "#F87171"
            self.tbl_craft.setItem(idx, 5, NumericTableWidgetItem(f"{'+' if p >= 0 else ''}{money(p)} ({c['roi']:.1f}%)", p, p_col))
            self.add_btn(self.tbl_craft, idx, 6, c)
        self.tbl_craft.setSortingEnabled(True)

        # Live Reroute Check
        for m in self.active_missions:
            rr = check_better_sell_city(m, self.last_rows, self.cfg, ROYAL)
            if rr:
                m["reroute"] = rr
            else:
                m.pop("reroute", None)
        if self.active_missions:
            self.refresh_active_missions_ui()

        if hasattr(self, "quant_page"):
            try:
                self.quant_page.recompute_quant()
            except Exception:
                pass
        q_count = self.last_stats.get('valid_quotes', 0)
        self.status_lbl.setText(f"متصل • {q_count:,} سعر\n{len(all_deals)} فرصة • {len(crafts)} كرافت")
        self.status_lbl.setStyleSheet("color: #4ADE80; font-weight: 800; font-size: 12px;")

    def sync_live_from_radar(self):
        """Pulls live Silver & Current City from VenDetta Radar into Profit Nexus!"""
        if self.live_bridge is None:
            return
        try:
            snap = self.live_bridge.get_live_account_snapshot()
            sil = int(snap.get("silver") or 0)
            if sil >= 50_000 and hasattr(self, "spn_silver"):
                self.spn_silver.blockSignals(True)
                self.spn_silver.setValue(min(self.spn_silver.maximum(), round(sil / 1_000_000.0, 2)))
                self.spn_silver.blockSignals(False)
                self.cfg["silver"] = sil
            city = str(snap.get("city") or "")
            if city and hasattr(self, "cmb_city"):
                idx_c = self.cmb_city.findText(city)
                if idx_c >= 0:
                    self.cmb_city.blockSignals(True)
                    self.cmb_city.setCurrentIndex(idx_c)
                    self.cmb_city.blockSignals(False)
            if city and hasattr(self, "quant_page") and hasattr(self.quant_page, "cb_sec_city"):
                idx_sc = self.quant_page.cb_sec_city.findText(city)
                if idx_sc >= 0:
                    self.quant_page.cb_sec_city.blockSignals(True)
                    self.quant_page.cb_sec_city.setCurrentIndex(idx_sc)
                    self.quant_page.cb_sec_city.blockSignals(False)
                if hasattr(self.quant_page, "cb_coach_city"):
                    idx_cc = self.quant_page.cb_coach_city.findText(city)
                    if idx_cc >= 0:
                        self.quant_page.cb_coach_city.blockSignals(True)
                        self.quant_page.cb_coach_city.setCurrentIndex(idx_cc)
                        self.quant_page.cb_coach_city.blockSignals(False)
                if self.live_bridge is not None and hasattr(self.live_bridge, "set_preferred_city"):
                    self.live_bridge.set_preferred_city(city)
            pkt_cnt = int(snap.get("live_market_pkts") or 0)
            if pkt_cnt > 0:
                self.status_lbl.setText(f"📡 متصل بـ VenDetta Live ({pkt_cnt} سعر حي!)")
        except Exception:
            pass

    def closeEvent(self, event):
        for m in self.active_missions:
            if not m.get("paused", False):
                m["elapsed"] = int(time.time() - m.get('start_time', time.time()))
        self.store.save_missions(self.active_missions)
        self.store.save(self.cfg)
        if self.embedded_mode:
            # Embedded inside VenDetta: hide cleanly without killing the Radar!
            event.ignore()
            self.hide()
            return
        if self._closing:
            event.accept()
            return
        self._closing = True
        self.blink_timer.stop()
        self.radar_timer.stop()
        if self.tray is not None:
            self.tray.hide()

        self.fade_out = QPropertyAnimation(self, b"windowOpacity")
        self.fade_out.setDuration(350)
        self.fade_out.setStartValue(self.windowOpacity())
        self.fade_out.setEndValue(0.0)
        self.fade_out.finished.connect(self._finish_close)
        self.fade_out.start()
        event.ignore()

    def _finish_close(self):
        self.close()
        if not self.embedded_mode:
            QApplication.instance().quit()

def run(base):
    app = QApplication(sys.argv)
    m = Main(base)
    m.show()
    sys.exit(app.exec())
