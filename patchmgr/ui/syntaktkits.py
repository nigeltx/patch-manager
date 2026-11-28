"""Send kits to Syntakt: builds the six DRUMS-2 genre kit patterns (A01–A06) over MIDI, one kit at a time.
For each kit: 1 select its pattern (program change), 2 set the machines by hand, 3 send the values (control changes),
4 save on the Syntakt."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QVBoxLayout)

from ..library import syntaktkits as sk

BEFORE = ("<b>Once, before the first kit</b> — on the Syntakt, SETTINGS › MIDI CONFIG › PORT CONFIG: "
          "<b>RECEIVE CC/NRPN</b> and <b>RECEIVE PROG CH</b> on, and INPUT FROM including USB. Keep the Syntakt "
          "stopped. The values are the ones in Syntakt_DRUMS-2_Kits_v1.0.pdf.")
MACHINES = " · ".join(f"{t[0]} {t[2]}" for t in sk.TRACKS)
STEPS = ("<b>1</b> Select pattern — the Syntakt switches to {slot}.<br>"
         "<b>2</b> On the Syntakt, set each track's machine by hand ([TRK] + [TRIG n], then [FUNC] + [SYN], pick, "
         "[YES]): " + MACHINES + ".<br>"
         "<b>3</b> Send sounds — all 12 tracks: SYN page, filter, sends and level (the machines must already be "
         "right: the values mean different things on different machines).<br>"
         "<b>4</b> On the Syntakt: SETTINGS › PATTERN › SAVE TO PROJ, then FUNC + SETTINGS. Then Next kit.<br>"
         "Still by hand: the shaker and ride samples (tracks 5 and 6), the kick and rumble TUNE for the song, and the "
         "FX track (delay, reverb, drive — see the PDF).")


class SendKitsDialog(QDialog):
    def __init__(self, parent, session):
        super().__init__(parent)
        self.session = session
        self.setWindowTitle("Send kits to Syntakt")
        self.resize(640, 520)
        self.kits = sk.BASE
        lay = QVBoxLayout(self)
        intro = QLabel(BEFORE); intro.setWordWrap(True)
        lay.addWidget(intro)
        self.list = QListWidget()
        for g in self.kits:
            QListWidgetItem(f"{g['slot']}  {g['name']}", self.list)
        self.list.setCurrentRow(0)
        self.list.currentRowChanged.connect(self._show)
        lay.addWidget(self.list)
        self.steps = QLabel(); self.steps.setWordWrap(True); self.steps.setTextFormat(Qt.RichText)
        lay.addWidget(self.steps)
        row = QHBoxLayout()
        row.addWidget(QLabel("Tracks:"))
        self.only = QComboBox()
        self.only.addItem("All 12", None)
        for t in sk.TRACKS:
            self.only.addItem(f"Track {t[0]} only — {t[1]} ({t[2]})", t[0])
        self.only.setToolTip("Track 1 only is a quick first test: send it, then look at track 1's SYN page")
        row.addWidget(self.only, 1)
        lay.addLayout(row)
        btns = QHBoxLayout()
        self.b_select = QPushButton("1  Select pattern"); self.b_select.clicked.connect(self.select)
        self.b_send = QPushButton("3  Send sounds"); self.b_send.clicked.connect(self.send)
        self.b_next = QPushButton("4  Saved — next kit"); self.b_next.clicked.connect(self.next)
        close = QPushButton("Close"); close.clicked.connect(self.accept)
        for b in (self.b_select, self.b_send, self.b_next):
            btns.addWidget(b)
        btns.addStretch(1); btns.addWidget(close)
        lay.addLayout(btns)
        self.status = QLabel(""); self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self._show(0)

    def kit(self):
        return self.kits[max(0, self.list.currentRow())]

    def _show(self, _row):
        g = self.kit()
        self.steps.setText(f"<b>{g['slot']} {g['name']}</b> — {g['bpm']}<br>" + STEPS.format(slot=g["slot"]))
        self.status.setText("")

    def _driver(self):
        drv = self.session.drivers.get("syntakt")
        if not drv or not self.session.ready("syntakt") or drv.dev is None:
            QMessageBox.information(self, "Send kits to Syntakt", "The Syntakt isn't connected over USB.")
            return None
        return drv

    def select(self):
        drv = self._driver()
        if drv:
            sk.select_pattern(drv.dev, drv.channel, self.kit())
            self.session.log(f"KITS program change {self.kit()['pgm']} on channel {drv.channel} ({self.kit()['slot']})")
            self.status.setText(f"Sent program change {self.kit()['pgm']} on channel {drv.channel}: the Syntakt should "
                                f"now show pattern {self.kit()['slot']}.")

    def send(self):
        drv = self._driver()
        if not drv:
            return
        only = self.only.currentData()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = sk.send_kit(drv.dev, drv.channel, self.kit(), only=only)
        finally:
            QApplication.restoreOverrideCursor()
        what = f"track {only}" if only else "all 12 tracks"
        self.session.log(f"KITS sent {n} control changes for {self.kit()['slot']} ({what})")
        self.status.setText(f"Sent {n} settings to {what} of {self.kit()['slot']}. Check them on the Syntakt, then save "
                            "(step 4).")

    def next(self):
        r = self.list.currentRow()
        if r < len(self.kits) - 1:
            self.list.setCurrentRow(r + 1)
        else:
            self.status.setText("All six kits done. Run the checks in Section 11 of the PDF.")
