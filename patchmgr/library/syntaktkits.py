"""The six DRUMS-2 genre kits for the Syntakt (Syntakt_DRUMS-2_Kits_v1.0.pdf, Studio › Patches › Syntakt) and the
MIDI control changes that set them, so Send kits to Syntakt can build each kit pattern without knob-turning.

CC 15 picks a track's machine, CC 17–24 are that machine's SYN-page parameters, CC 74–77 and 71 the filter, CC 84/85
the delay and reverb sends and CC 7 the AMP volume (the Syntakt's MIDI map, midi.guide). Track n listens on channel n.
The kit pattern is picked first with a program change on the AUTO CHANNEL (A01 = 0). Saving stays on the Syntakt:
SETTINGS › PATTERN › SAVE TO PROJ after each kit.
"""
import re
import time


# Deluge DRUMS-2 rows, bottom first: (row, voice, Syntakt track, note)
ROWS = [
    (1, "Kick", 9, 60), (2, "Kick 2 (rumble)", 1, 60), (3, "Snare", 10, 60), (4, "Rim", 11, 60), (5, "Clap", 2, 60),
    (6, "Closed hat", 12, 60), (7, "Open hat", 4, 60), (8, "Shaker / perc", 5, 60), (9, "Perc / FX", 3, 60),
    (10, "High tom", 8, 60), (11, "Mid tom", 8, 55), (12, "Low tom", 8, 50), (13, "Crash", 7, 60), (14, "Ride", 6, 60),
]

# Syntakt tracks: (track, voice, machine, voice type, Deluge rows)
TRACKS = [
    (1, "Kick 2 (rumble)", "BD MODERN", "Digital", "2"),
    (2, "Clap", "CP VINTAGE", "Digital", "5"),
    (3, "Perc / FX", "PC CARBON", "Digital", "9"),
    (4, "Open hat", "CY ALLOY", "Digital", "7"),
    (5, "Shaker / perc", "SP TWINSHOT", "Digital, sample", "8"),
    (6, "Ride", "SP TWINSHOT", "Digital, sample", "14"),
    (7, "Crash", "CY ALLOY", "Digital", "13"),
    (8, "Toms", "PC CARBON", "Digital", "10, 11, 12"),
    (9, "Kick", "BD HARD", "Analog drum", "1"),
    (10, "Snare", "SD HARD", "Analog drum", "3"),
    (11, "Rim", "RS HARD", "Analog drum", "4"),
    (12, "Closed hat", "CH CLASSIC", "Analog cymbal", "6"),
]

BASE = [  # from Appendix C: kick, click, snare, clap, closed hat, open hat, tom/zap, ride, shaker
    dict(name="Psydub", slot="A01", pgm=0, bpm="about 75 BPM", swing="54%",
         feel="Dub and reggae weight: a round kick, a one-drop snare, skanking hats and big delay throws.",
         kick="TUNE to the song's root · STIM 45 · SNAP 15 · DEC 65 · WAV sine · HOLD 25 · TICK 15 · OVER 15",
         snare="TUNE −3 · STIM 30 · SDEP 25 · DEC 50 · TICK 30 · NDEC 60 · NLEV 65 · DEL 60 · REV 40",
         clap="SPCR 55 · PNCH Off · DEC 45 · BAL 45 · BODY 55 · BENV 45 · level 70 · DEL 40",
         ch="TUNE −4 · DEC 20 · NCOL 45 · OVER 0",
         oh="TUNE 0 · SHIM 35 · PNCH Off · DEC 50 · RADIO 45 · MOD 50 · MENV 30 · FLTR Highpass FREQ 65",
         zap="FLTR Lowpass FREQ 40, RESO 118, ENV +30 · DEL 60",
         ride="DEC1 70 · FLT1 +15 · REV 30", shaker="DEC1 45 · FLT1 +20 · level 70",
         fx="Delay TIME 24 (dotted eighth), FDBK 60, X on, LPF 70 · Reverb DEC 100, PRE 30 · FX track DRIVE 0.5.",
         tick=0, rumble=(55, 30, 40, 30), toms=("60", ""), rim="DEL 50", crash_rev=50),
    dict(name="Psybient", slot="A02", pgm=1, bpm="about 85 BPM", swing="58%",
         feel="Soft, sparse and spacious. The drums sit back and the room does the work.",
         kick="TUNE to the song's root · STIM 40 · SNAP 10 · DEC 70 · WAV sine · HOLD 20 · TICK 10 · OVER 10",
         snare="TUNE −2 · STIM 25 · SDEP 20 · DEC 55 · TICK 20 · NDEC 70 · NLEV 60 · REV 60",
         clap="SPCR 60 · PNCH Off · DEC 55 · BAL 50 · BODY 60 · BENV 50 · level 70 · REV 60",
         ch="TUNE −6 · DEC 25 · NCOL 40 · OVER 0",
         oh="TUNE −5 · SHIM 30 · PNCH Off · DEC 70 · RADIO 40 · MOD 45 · MENV 35 · FLTR Highpass FREQ 60 · REV 40",
         zap="FLTR Lowpass FREQ 42, RESO 120 · DEL 50",
         ride="DEC1 100 · FLT1 0 · REV 50", shaker="DEC1 60 · FLT1 +10",
         fx="Delay TIME 32 (quarter), FDBK 55 · Reverb DEC 105, PRE 20 · FX track DRIVE 0.0.",
         tick=0, rumble=(60, 20, 38, 40), toms=("70", " · REV 40"), rim="DEC 18 · REV 40", crash_rev=50),
    dict(name="Psychill", slot="A03", pgm=2, bpm="about 100–105 BPM", swing="55%",
         feel="Downtempo with a groove: a rounder kick, a roomy half-time snare, swung percussion. PC01 Velvet Dusk "
              "uses this one.",
         kick="TUNE to the song's root · STIM 35 · SNAP 30 · DEC 55 · WAV sine · HOLD 15 · TICK 30 · OVER 25",
         snare="TUNE 0 · STIM 20 · SDEP 25 · DEC 40 · TICK 35 · NDEC 50 · NLEV 70 · OVER 20 · REV 40",
         clap="SPCR 50 · PNCH On · DEC 45 · BAL 45 · BODY 55 · BENV 40 · REV 40",
         ch="TUNE −2 · DEC 18 · NCOL 50 · OVER 0",
         oh="TUNE +5 · SHIM 40 · PNCH Off · DEC 55 · RADIO 50 · MOD 55 · MENV 30 · FLTR Highpass FREQ 65",
         zap="FLTR Lowpass FREQ 44, RESO 110, ENV +20 · DEL 30",
         ride="DEC1 80 · FLT1 +10 · REV 30", shaker="DEC1 50 · FLT1 +20",
         fx="Delay TIME 24 (dotted eighth), FDBK 40 · Reverb DEC 80, PRE 15 · FX track DRIVE 0.5.",
         tick=5, rumble=(45, 45, 42, 25), toms=("50", ""), rim="REV 20", crash_rev=30),
    dict(name="Progressive psy", slot="A04", pgm=3, bpm="about 136 BPM", swing="50%",
         feel="Smooth, deep and driving. A tight kick that leaves the bass room, rolling hats, long builds.",
         kick="TUNE to the song's root · STIM 25 · SNAP 50 · DEC 38 · WAV sine · HOLD 12 · TICK 40 · OVER 30",
         snare="TUNE +1 · STIM 15 · SDEP 25 · DEC 28 · TICK 40 · NDEC 40 · NLEV 70 · OVER 20 · level 70",
         clap="SPCR 45 · PNCH On · DEC 38 · BAL 45 · BODY 50 · BENV 35 · REV 25",
         ch="TUNE +1 · DEC 14 · NCOL 55 · OVER 5",
         oh="TUNE +5 · SHIM 45 · PNCH Off · DEC 40 · RADIO 55 · MOD 60 · MENV 30 · FLTR Highpass FREQ 70",
         zap="FLTR Lowpass FREQ 46, RESO 112, ENV +35, DEC 25",
         ride="DEC1 55 · FLT1 +20 · REV 20", shaker="DEC1 40 · FLT1 +30 · level 70",
         fx="Delay TIME 24 (dotted eighth), FDBK 35 on the percussion only · Reverb DEC 65, PRE 10 · FX track DRIVE 1.0.",
         tick=10, rumble=(35, 60, 45, 15), toms=("40", ""), rim="dry · OVER 20", crash_rev=30),
    dict(name="Goa trance", slot="A05", pgm=4, bpm="about 142 BPM", swing="50%",
         feel="The 1990s sound: punchy, saturated, bright hats, squelchy acid on top.",
         kick="TUNE to the song's root · STIM 22 · SNAP 55 · DEC 32 · WAV sine · HOLD 10 · TICK 45 · OVER 50",
         snare="TUNE +3 · STIM 15 · SDEP 30 · DEC 25 · TICK 50 · NDEC 35 · NLEV 85 · OVER 35",
         clap="SPCR 35 · PNCH On · DEC 30 · BAL 40 · BODY 50 · BENV 30 · OVER 25 · REV 20",
         ch="TUNE +4 · DEC 12 · NCOL 70 · OVER 15",
         oh="TUNE +10 · SHIM 50 · PNCH Off · DEC 35 · RADIO 60 · MOD 65 · MENV 30 · OVER 15 · FLTR Highpass FREQ 70",
         zap="FLTR Lowpass FREQ 48, RESO 118, ENV +50, DEC 18",
         ride="DEC1 65 · FLT1 +20", shaker="DEC1 35 · FLT1 +30 · level 70",
         fx="Delay TIME 24, FDBK 30 · Reverb DEC 50, PRE 10 · FX track DRIVE 2.0 for the saturated edge.",
         tick=10, rumble=(30, 75, 48, 10), toms=("35", ""), rim="dry · OVER 20", crash_rev=30),
    dict(name="Full-on psytrance", slot="A06", pgm=5, bpm="about 143 BPM", swing="50%",
         feel="Tight and dry. A short kick that leaves room for the rolling bass between the beats. PS01 Fractal Dawn "
              "uses this one.",
         kick="TUNE to the song's root · STIM 20 · SNAP 60 · DEC 30 · WAV sine · HOLD 10 · TICK 50 · OVER 40",
         snare="TUNE +2 · STIM 15 · SDEP 30 · DEC 25 · TICK 50 · NDEC 35 · NLEV 80 · OVER 30",
         clap="SPCR 40 · PNCH On · DEC 35 · BAL 40 · BODY 50 · BENV 30 · OVER 20 · REV 20",
         ch="TUNE +3 · DEC 12 · NCOL 60 · OVER 10",
         oh="TUNE +8 · SHIM 45 · PNCH Off · DEC 38 · RADIO 55 · MOD 60 · MENV 30 · OVER 10 · FLTR Highpass FREQ 70",
         zap="FLTR Lowpass FREQ 48, RESO 115, ENV +40, DEC 20",
         ride="DEC1 60 · FLT1 +20", shaker="DEC1 40 · FLT1 +30 · level 70",
         fx="Delay TIME 24, FDBK 30 on the percussion only · Reverb DEC 40, PRE 5 · FX track DRIVE 1.5.",
         tick=10, rumble=(28, 70, 46, 10), toms=("30", ""), rim="dry · OVER 20", crash_rev=30),
]


def val(s, key):
    m = re.search(rf"\b{key} ([+−-]?\d+)", s)
    return int(m.group(1).replace("−", "-")) if m else 0


def signed(n):
    return f"+{n}" if n > 0 else ("0" if n == 0 else f"−{-n}")


def derive(g):
    """The settings for all 12 tracks of one genre kit, track 1 first."""
    kick = g["kick"]
    if g["tick"]:
        t = val(kick, "TICK")
        kick = kick.replace(f"TICK {t}", f"TICK {t + g['tick']}")
    dec, over, freq, rev = g["rumble"]
    oh = g["oh"]
    crash = (f"Copy of track 4, then: TUNE {signed(val(oh, 'TUNE') - 5)} · SHIM {val(oh, 'SHIM') + 10} · PNCH Off · DEC 100 · "
             f"RADIO {val(oh, 'RADIO')} · MOD {val(oh, 'MOD')} · MENV 30 · FLTR Highpass FREQ 50 · REV {g['crash_rev']}")
    rim = "TUNE 0 · STIM 10 · SDEP 20 · DEC 12 · TICK 70 · NLEV 25 · OVER 10"
    if "DEC 18" in g["rim"]:
        rim = rim.replace("DEC 12", "DEC 18")
    extra = g["rim"].replace("DEC 18 · ", "")
    if "OVER 20" in extra:
        rim = rim.replace("OVER 10", "OVER 20")
        extra = "no sends"
    rim += " · " + extra
    return [
        f"TUNE = the kick's · SWEP 15 · PNCH On · DEC {dec} · SMOD 0 · TMOD 25 · MENV 15 · OVER {over} · "
        f"FLTR Lowpass FREQ {freq}, RESO 20 · DEL 0 · REV {rev}",
        g["clap"],
        "TUNE +12 · SWEP 90 · PNCH Off · DEC 30 · INHM 60 · MOD 50 · MENV 40 · OVER 10 · " + g["zap"],
        oh,
        g["shaker"] + " · MIX fully to sample 1",
        g["ride"] + " · MIX fully to sample 1",
        crash,
        f"TUNE 0 · SWEP 35 · PNCH Off · DEC {g['toms'][0]} · INHM 0 · MOD 15 · MENV 20 · OVER 10{g['toms'][1]}",
        kick + " · no sends",
        g["snare"],
        rim,
        g["ch"],
    ]




# ---------------------------------------------------------------- MIDI

MACHINE = {"BD MODERN": 0, "CY ALLOY": 2, "PC CARBON": 3, "CP VINTAGE": 7, "BD HARD": 8, "SD HARD": 14,
           "RS HARD": 18, "CH CLASSIC": 22, "SP TWINSHOT": 44}
# SYN page: label -> CC, per machine. "c" = centred (64 = 0), "b" = On/Off, "w" = waveform
SYN = {
    "BD MODERN": {"TUNE": (17, "c"), "SWEP": 18, "PNCH": (19, "b"), "DEC": 20, "SMOD": 21, "TMOD": 22, "MENV": 23, "OVER": 24},
    "CP VINTAGE": {"TUNE": (17, "c"), "SPCR": 18, "PNCH": (19, "b"), "DEC": 20, "BAL": 21, "BODY": 22, "BENV": 23, "OVER": 24},
    "PC CARBON": {"TUNE": (17, "c"), "SWEP": 18, "PNCH": (19, "b"), "DEC": 20, "INHM": 21, "MOD": 22, "MENV": 23, "OVER": 24},
    "CY ALLOY": {"TUNE": (17, "c"), "SHIM": 18, "PNCH": (19, "b"), "DEC": 20, "RADIO": 21, "MOD": 22, "MENV": 23, "OVER": 24},
    "SP TWINSHOT": {"TUN1": (17, "c"), "FLT1": (19, "c"), "DEC1": 20, "MIX": (23, "c"), "OVER": 24},
    "BD HARD": {"TUNE": (17, "c"), "STIM": 18, "SNAP": 19, "DEC": 20, "WAV": (21, "w"), "HOLD": 22, "TICK": 23, "OVER": 24},
    "SD HARD": {"TUNE": (17, "c"), "STIM": 18, "SDEP": 19, "DEC": 20, "TICK": 21, "NDEC": 22, "NLEV": 23, "OVER": 24},
    "RS HARD": {"TUNE": (17, "c"), "STIM": 18, "SDEP": 19, "DEC": 20, "TICK": 22, "NLEV": 23, "OVER": 24},
    "CH CLASSIC": {"TUNE": (17, "c"), "DEC": 20, "NCOL": 23, "OVER": 24},
}
COMMON = {"FREQ": 74, "RESO": 75, "ENV": (77, "c"), "FDEC": 71, "DEL": 84, "REV": 85, "LEVEL": 7}
CC_MACHINE, CC_FTYPE = 15, 76
FTYPE = {"Lowpass": 0, "Highpass": 1}


def num(s):
    return int(s.replace("−", "-").replace("+", ""))


def parse(text):
    """'TUNE −3 · STIM 30 · FLTR Lowpass FREQ 40, RESO 118, ENV +30 · DEL 60' -> ordered dict of label: value."""
    out = {}
    text = re.sub(r"^Copy of track 4, then: ", "", text)
    for part in text.split(" · "):
        part = part.strip()
        if part.startswith("FLTR "):
            words = part[5:].split(" ", 1)
            out["FTYPE"] = FTYPE[words[0]]
            for item in words[1].split(", "):
                k, v = item.rsplit(" ", 1)
                out["FDEC" if k == "DEC" else k] = num(v)
        elif part.startswith("TUNE") and not re.match(r"TUNE [+−-]?\d+$", part):
            out["TUNE"] = 0                       # "to the song's root" / "= the kick's": set by ear later
        elif part == "MIX fully to sample 1":
            out["MIX"] = -64
        elif part in ("no sends", "dry"):
            out.setdefault("DEL", 0); out.setdefault("REV", 0)
        elif part.startswith("level "):
            out["LEVEL"] = num(part.split()[1])
        else:
            k, v = part.rsplit(" ", 1)
            if v in ("On", "Off"):
                out[k] = 1 if v == "On" else 0
            elif k == "WAV":
                out[k] = {"sine": 0, "asymmetric": 1, "triangle": 2}[v]
            else:
                out[k] = num(v)
    return out


def track_messages(track, machine, values, set_machine=False):
    """[(channel, cc, value)] for one track: filter type, then the rest. The machine itself is NOT sent by default:
    on Nigel's Syntakt (OS 1.41, 28 Nov 2026) CC 15 picked the wrong machines, and the same value gave different
    machines on different tracks — so machines are set by hand and only the values go over MIDI."""
    msgs = [(track, CC_MACHINE, MACHINE[machine])] if set_machine else []
    table = {**COMMON, **SYN[machine]}
    if "FTYPE" in values:
        msgs.append((track, CC_FTYPE, values["FTYPE"]))
    for k, v in values.items():
        if k == "FTYPE":
            continue
        if k == "TUNE" and machine == "SP TWINSHOT":
            k = "TUN1"
        spec = table.get(k)
        if spec is None:
            raise KeyError(f"track {track} {machine}: no CC for {k}")
        cc, kind = spec if isinstance(spec, tuple) else (spec, "")
        val = 64 + v if kind == "c" else v
        msgs.append((track, cc, max(0, min(127, val))))
    return msgs


def kit_messages(genre, set_machine=False):
    """All messages for one genre kit, track 1 to 12. Track 7 (the crash) starts from track 4's values."""
    texts = derive(genre)
    vals = [parse(t) for t in texts]
    crash = dict(vals[3]); crash.update(vals[6]); vals[6] = crash
    msgs = []
    for (track, _voice, machine, _type, _rows), v in zip(TRACKS, vals):
        msgs += track_messages(track, machine, v, set_machine)
    return msgs


def kits():
    return [(g["slot"], g["name"], g["pgm"], kit_messages(g)) for g in BASE]


def send_kit(dev, auto_channel, kit, only=None, pause=0.004, after_machine=0.05):
    """Send one kit's messages over dev (patchmgr.midi.hub.Device); only=a track number sends just that track.
    Returns how many messages were sent."""
    n = 0
    for ch, cc, v in kit_messages(kit):
        if only and ch != only:
            continue
        dev.send([0xB0 | (ch - 1), cc, v])
        n += 1
        time.sleep(after_machine if cc == CC_MACHINE else pause)
    return n


def select_pattern(dev, auto_channel, kit):
    """Program change on the AUTO CHANNEL: A01 = 0 … A06 = 5. The Syntakt switches at once when stopped."""
    dev.send([0xC0 | (auto_channel - 1), kit["pgm"]])
