# =============================================================================
#  Norns qremote Controller — Raspberry Pi Pico H
#  CircuitPython 8.x+
#
#  3 arcade buttons  → Norns K1, K2, K3
#  3 rotary encoders → Norns E1, E2, E3  (no push switch)
#
#  Communicates via USB MIDI CC messages to the qremote Norns mod:
#  https://github.com/Quixotic7/qremote
#
#  WIRING
#  ─────────────────────────────────────────────────────────────────────────────
#  ARCADE BUTTONS  (normally-open — one leg to GPIO, other leg to GND)
#    K1  →  GP18
#    K2  →  GP2
#    K3  →  GP22
#
#  ROTARY ENCODERS  (EC11 or similar, 2-pin quadrature — no push needed)
#    E1 CLK (A)  →  GP7      E1 DT (B)  →  GP8
#    E2 CLK (A)  →  GP20     E2 DT (B)  →  GP16   ← CLK/DT swapped to reverse direction
#    E3 CLK (A)  →  GP13     E3 DT (B)  →  GP14
#    All encoder GND pins → GND
#    Do NOT connect encoder VCC — internal pull-ups are used
#
#  USB: Pico H micro-USB → Norns USB-A port
#
#  QREMOTE DEFAULT MIDI MAPPINGS  (MIDI channel 10)
#  ─────────────────────────────────────────────────────────────────────────────
#    E1 CW  → CC 58 val 65    E1 CCW → CC 58 val 63
#    E2 CW  → CC 62 val 65    E2 CCW → CC 62 val 63
#    E3 CW  → CC 63 val 65    E3 CCW → CC 63 val 63
#    K1 dn  → CC 85 val 127   K1 up  → CC 85 val 0
#    K2 dn  → CC 87 val 127   K2 up  → CC 87 val 0
#    K3 dn  → CC 88 val 127   K3 up  → CC 88 val 0
# =============================================================================

import board
import digitalio
import usb_midi
import adafruit_midi
from adafruit_midi.control_change import ControlChange
import time

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG — change these to match your qremote parameter settings on Norns
# ─────────────────────────────────────────────────────────────────────────────

MIDI_CHANNEL    = 10          # qremote default is channel 10 (1-indexed)

# Encoder CC numbers for E1, E2, E3
ENC_CC          = [58, 62, 63]
ENC_CW_VALUE    = 65          # sent on clockwise turn
ENC_CCW_VALUE   = 63          # sent on counter-clockwise turn

# Button CC numbers for K1, K2, K3
BTN_CC          = [85, 87, 88]
BTN_ON_VALUE    = 127         # sent on button press
BTN_OFF_VALUE   = 0           # sent on button release

# GPIO pin assignments
BTN_PINS        = [board.GP18, board.GP2,  board.GP22]   # K1, K2, K3
ENC_CLK_PINS    = [board.GP7,  board.GP20, board.GP13]   # E1, E2, E3 CLK
ENC_DT_PINS     = [board.GP8,  board.GP16, board.GP14]   # E1, E2, E3 DT  (E2 swapped to reverse)

# Debounce timings (seconds)
BTN_DEBOUNCE_S  = 0.005       # 5 ms — suits most arcade buttons
ENC_DEBOUNCE_S  = 0.001       # 1 ms — tight window for encoder edges

# ─────────────────────────────────────────────────────────────────────────────
# SETUP
# ─────────────────────────────────────────────────────────────────────────────

midi = adafruit_midi.MIDI(
    midi_out=usb_midi.ports[1],
    out_channel=MIDI_CHANNEL - 1    # adafruit_midi uses 0-indexed channels
)

# Arcade buttons — input with internal pull-up, active LOW when pressed
buttons = []
for pin in BTN_PINS:
    b = digitalio.DigitalInOut(pin)
    b.direction = digitalio.Direction.INPUT
    b.pull = digitalio.Pull.UP
    buttons.append(b)

btn_state     = [True] * 3    # True = released (HIGH with pull-up)
btn_last_time = [0.0]  * 3

# Rotary encoder CLK and DT pins — input with internal pull-up
enc_clk = []
enc_dt  = []
for i in range(3):
    clk = digitalio.DigitalInOut(ENC_CLK_PINS[i])
    clk.direction = digitalio.Direction.INPUT
    clk.pull = digitalio.Pull.UP

    dt = digitalio.DigitalInOut(ENC_DT_PINS[i])
    dt.direction = digitalio.Direction.INPUT
    dt.pull = digitalio.Pull.UP

    enc_clk.append(clk)
    enc_dt.append(dt)

enc_last_clk  = [enc_clk[i].value for i in range(3)]
enc_last_time = [0.0] * 3

# ─────────────────────────────────────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────────────────────────────────────

print("Norns qremote controller ready — USB MIDI active")
print(f"MIDI channel {MIDI_CHANNEL} | Buttons: CC {BTN_CC} | Encoders: CC {ENC_CC}")

while True:
    now = time.monotonic()

    # ── Arcade buttons (K1 / K2 / K3) ────────────────────────────────────────
    for i, btn in enumerate(buttons):
        reading = btn.value                      # True = not pressed (pull-up)
        if reading != btn_state[i] and (now - btn_last_time[i]) >= BTN_DEBOUNCE_S:
            btn_state[i]     = reading
            btn_last_time[i] = now
            value = BTN_OFF_VALUE if reading else BTN_ON_VALUE
            midi.send(ControlChange(BTN_CC[i], value))
            print(f"K{i+1} {'released' if reading else 'pressed'} "
                  f"-> CC {BTN_CC[i]} val {value}")

    # ── Rotary encoders (E1 / E2 / E3) ───────────────────────────────────────
    for i in range(3):
        clk_val = enc_clk[i].value
        if clk_val != enc_last_clk[i]:
            if (now - enc_last_time[i]) >= ENC_DEBOUNCE_S:
                enc_last_time[i] = now
                # Determine direction on CLK falling edge
                if clk_val is False:
                    if enc_dt[i].value != clk_val:
                        # DT is HIGH when CLK falls -> clockwise
                        midi.send(ControlChange(ENC_CC[i], ENC_CW_VALUE))
                        print(f"E{i+1} CW  -> CC {ENC_CC[i]} val {ENC_CW_VALUE}")
                    else:
                        # DT is LOW when CLK falls -> counter-clockwise
                        midi.send(ControlChange(ENC_CC[i], ENC_CCW_VALUE))
                        print(f"E{i+1} CCW -> CC {ENC_CC[i]} val {ENC_CCW_VALUE}")
            enc_last_clk[i] = clk_val

    time.sleep(0.001)
