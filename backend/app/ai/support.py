"""Project-specific answers that need no model, network or recorded measurements."""
import re

TOPICS = [
    (r"\b(tft|uno|arduino|display|screen)\b", "display"),
    (r"\b(75\s*bpm|stuck at 75|demo|simulated|synthetic|simulation)\b", "demo"),
    (r"\b(esp32|com\d+|usb|wi ?fi|pairing|receiver|offline|disconnected|no data|no packets)\b", "link"),
    (r"\b(gaps?|missing samples?|flat(line)?|dropped|packet loss|frozen graph)\b", "samples"),
    (r"\b(ollama|model timeout|ai timeout|ai offline|assistant slow)\b", "model"),
]

def answer(question):
    q = re.sub(r"[-_/]+", " ", question.casefold())
    if re.search(r"\b(body|skin|electrodes?|patient|symptoms?|diagnos\w*|medication|pain|dizzy|healthy|normal|safe|dangerous)\b", q):
        return ""
    topics = {name for pattern, name in TOPICS if re.search(pattern, q)}
    notes = []
    if "demo" in topics:
        notes.append("The demo recording repeats 75 BPM. Check the source label first. A value of 75 alone cannot identify the source. A simulated recording cannot verify a TFT.")
    if "display" in topics:
        if re.search(r"\b(old|older|different screen|changed|firmware|update|version)\b", q):
            notes.append("The current Uno sketch shows PulseBridge and DISPLAY SAMPLE. An older layout may be a different sketch. Check the board and shield model against the project before replacing firmware. An ESP32 update message indicates an older packet format.")
        elif re.search(r"\b(blank|white|black)\b", q):
            notes.append("A blank display cannot confirm a UART fault. With power removed, check the shield orientation and model against the MCUFRIEND sketch. WAITING means the display code is running.")
        elif "waiting" in q:
            notes.append("WAITING means the Uno lacks a recent valid frame. On a disconnected simulator bench, check the one-way serial path and confirm both sketches use 115200 baud. A working web stream cannot verify that path.")
        else:
            notes.append("The ESP32 sends separate Wi-Fi and serial copies. In Live monitoring, open Compare a TFT sample and enter the number after #. Compare BPM, RR and quality for that same number. A missing frame may have aged out of the 120-frame window. The Uno sends no acknowledgement.")
    if "link" in topics and "model" not in topics:
        notes.append("Check the receiver status in Live monitoring. A COM port only identifies a serial interface. A connected browser only confirms the dashboard link. Look for an advancing ESP32 sample number to confirm incoming frames.")
    if "samples" in topics:
        notes.append("In Session review, check coverage and constant packets separately. A sequence gap means sample positions are missing. A constant packet contains repeated values. Neither identifies the cause by itself.")
    if "model" in topics:
        notes.append("Select Built-in guide only and ask about TFT sync. If that works, the chat route is reachable. Check the configured provider and model name separately. Local troubleshooting works without Ollama.")
    return "\n\n".join(notes[:3])

