from patchmgr.library import syntaktkits as sk
BASE = sk.BASE


def by(msgs, ch):
    return {cc: v for c, cc, v in msgs if c == ch}


def test_all_six_kits_parse():
    ks = sk.kits()
    assert [k[0] for k in ks] == ["A01", "A02", "A03", "A04", "A05", "A06"]
    assert [k[2] for k in ks] == [0, 1, 2, 3, 4, 5]
    for _, _, _, msgs in ks:
        assert {c for c, _, _ in msgs} == set(range(1, 13))
        assert all(0 <= v <= 127 and 0 <= cc <= 127 for _, cc, v in msgs)


def test_machines_not_sent_by_default():
    assert not any(cc == 15 for _c, cc, _v in sk.kit_messages(BASE[0]))


def test_machines():
    m = sk.kit_messages(BASE[0], set_machine=True)
    machines = {c: v for c, cc, v in m if cc == 15}
    assert machines == {1: 0, 2: 7, 3: 3, 4: 2, 5: 44, 6: 44, 7: 2, 8: 3, 9: 8, 10: 14, 11: 18, 12: 22}
    # machine comes first on every track
    first = {}
    for c, cc, v in m:
        first.setdefault(c, cc)
    assert set(first.values()) == {15}


def test_psydub_values():
    m = sk.kit_messages(BASE[0])
    snare = by(m, 10)
    assert snare[17] == 61 and snare[18] == 30 and snare[23] == 65 and snare[84] == 60 and snare[85] == 40  # TUNE −3
    zap = by(m, 3)
    assert zap[76] == 0 and zap[74] == 40 and zap[75] == 118 and zap[77] == 94 and zap[17] == 76   # LP, ENV +30, TUNE +12
    kick = by(m, 9)
    assert kick[17] == 64 and kick[21] == 0 and kick[84] == 0 and kick[85] == 0      # tune by ear, sine, no sends
    crash = by(m, 7)
    assert crash[20] == 100 and crash[76] == 1 and crash[74] == 50 and crash[17] == 59 and crash[85] == 50
    toms = by(m, 8)
    assert toms[20] == 60 and toms[19] == 0
    shaker = by(m, 5)
    assert shaker[23] == 0 and shaker[7] == 70


def test_goa_zap_filter_decay_and_tick():
    goa = next(g for g in BASE if g["slot"] == "A05")
    m = sk.kit_messages(goa)
    assert by(m, 3)[71] == 18           # the zap's filter envelope decay
    assert by(m, 9)[23] == 55           # kick TICK 45 + 10 (no click layer)
    assert by(m, 11)[24] == 20 and by(m, 11)[84] == 0   # rim dry, OVER 20


class FakeDev:
    def __init__(self):
        self.sent = []

    def send(self, m):
        self.sent.append(list(m))


def test_send_and_select():
    d = FakeDev()
    n = sk.send_kit(d, 14, BASE[2], pause=0, after_machine=0)
    assert n == len(sk.kit_messages(BASE[2])) and all(m[0] & 0xF0 == 0xB0 for m in d.sent)
    assert not any(m[1] == 15 for m in d.sent)               # machines are set by hand
    d2 = FakeDev()
    sk.send_kit(d2, 14, BASE[2], only=11, pause=0, after_machine=0)
    assert {m[0] for m in d2.sent} == {0xB0 | 10} and [0xB0 | 10, 22, 70] in d2.sent   # rim, TICK 70
    d3 = FakeDev()
    sk.select_pattern(d3, 14, BASE[5])
    assert d3.sent == [[0xC0 | 13, 5]]


def test_dialog_offscreen():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from patchmgr.ui.syntaktkits import SendKitsDialog
    app = QApplication.instance() or QApplication([])

    class S:
        drivers = {}
        def ready(self, k): return False
        def log(self, t): pass
    dlg = SendKitsDialog(None, S())
    assert dlg.list.count() == 6 and "A01" in dlg.steps.text()
    dlg.next(); assert dlg.list.currentRow() == 1
