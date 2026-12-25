"""Small text classifier for PulseBridge support. No waveform classification."""
from collections import Counter
from datetime import datetime
from functools import lru_cache
import math
import re
import unicodedata

# Original training phrases. Each pipe separates a labeled example.
TRAIN = {
    "demo": "stuck at 75 bpm|why is it always 75|fixed heart rate demo|simulated values|simulation versus live|TFT different reading|TFT and web display disagree|why is my Arduino showing a different bpm|Arduino screen does not match dashboard|75 bpm बदलत नाही|75 क्यों दिखाता है|75 par atka hai",
    "timing": "500 hz|sampling frequency|sample interval|samples per second|two milliseconds|display refresh rate|सैंपल रेट|नमुना दर|how fast are samples sent|500hz sampling",
    "quality": "signal quality percent|bad signal|noisy waveform|signal noise|sqi score|low quality trace|signal interference|quality percentage|सिग्नल गुणवत्ता|सिग्नल क्वालिटी",
    "rate": "what is bpm|heart rate meaning|beats per minute|explain my latest heart rate|what is RR interval|time between beats|what do my bpm and rr values mean|धड़कन का मतलब|हृदयगती म्हणजे काय|bpm kya hai",
    "connection": "connect esp32|how to pair wifi|com port not found|no device data|no packets arriving|usb cable error|windows code 43|डिवाइस कनेक्ट कैसे करें|जोडणी कशी करावी|missing readings",
    "ecg": "what is ecg|electrocardiogram|electrical activity of the heart|what does ecg measure|single lead ecg|ecg trace meaning|ECG काय मोजते|ECG क्या मापता है|ecg kya hota hai|how does an ecg work",
    "replay": "export a recording|download my session|replay lab|open csv|freeze the graph|history tab|review my recordings|save a graph|रिकॉर्डिंग कैसे देखें|रेकॉर्डिंग कशी पाहू",
    "filter": "raw vs filtered|what is raw adc|filtered samples|adc counts|filtering changes the trace|signal processing filters|raw waveform|फिल्टर सिग्नल|फिल्टर केलेले नमुने|compare adc channels",
    "clock": "what time is it|date today|current local time|what day is it|show the clock|time zone|आज की तारीख|किती वाजले|आज कोणता दिवस आहे|abhi kya time hai",
}
TEXT = {
    "demo": (
        "The demo repeats a saved 75 BPM example. Open the device dashboard with Open-PulseBridge.bat. Check the source label and sample number. The web page and TFT can refresh at different times.",
        "डेमो में 75 BPM का उदाहरण दोहराया जाता है। Open-PulseBridge.bat खोलें और सैंपल नंबर देखें। दोनों स्क्रीन अलग समय पर बदल सकती हैं।",
        "डेमोमध्ये 75 BPM चे उदाहरण पुन्हा दिसते. Open-PulseBridge.bat उघडा आणि नमुना क्रमांक तपासा. दोन्ही स्क्रीन थोड्या वेगळ्या वेळी बदलू शकतात."),
    "timing": (
        "At 500 Hz the ESP32 takes one sample every 2 milliseconds. Both displays target an update every 100 samples, about five times a second.",
        "500 Hz पर हर 2 मिलीसेकंड में एक सैंपल आता है। हर 100 सैंपल पर दोनों स्क्रीन को अपडेट भेजा जाता है।",
        "500 Hz म्हणजे दर 2 मिलिसेकंदांनी एक नमुना. दर 100 नमुन्यांनंतर दोन्ही स्क्रीनसाठी माहिती पाठवली जाते."),
    "quality": (
        "Signal quality is the firmware’s estimate of recording clarity. It cannot tell you whether your heart is healthy. For a bench test, compare the raw and filtered traces and check for missing samples.",
        "सिग्नल का अंक रिकॉर्डिंग की स्पष्टता का अनुमान है। इससे दिल की सेहत नहीं पता चलती। छूटे हुए सैंपल देखें।",
        "हा गुण रेकॉर्डिंग किती स्पष्ट आहे याचा अंदाज आहे. त्यावरून हृदयाचे आरोग्य ठरत नाही. गहाळ नमुने तपासा."),
    "rate": (
        "BPM is the device’s estimate of beats per minute. RR is the time between two detected beats, in milliseconds. A dash means no current value is available. These numbers alone cannot diagnose a condition.",
        "BPM एक मिनट में धड़कनों का अनुमान है। RR दो पहचानी गई धड़कनों के बीच का समय है। डैश का मतलब है कि नई रीडिंग नहीं है। इनसे अकेले निदान नहीं होता।",
        "BPM म्हणजे एका मिनिटातील ठोक्यांचा अंदाज. RR म्हणजे दोन ओळखलेल्या ठोक्यांमधील वेळ. डॅश म्हणजे ताजे मोजमाप उपलब्ध नाही. यावरून निदान करता येत नाही."),
    "connection": (
        "For a bench test, disconnect the electrode cable. Check that Windows sees the ESP32 separately from the Uno. Use a USB data cable and Pair ESP32 on the device dashboard. Keep both devices on the same private Wi-Fi.",
        "इलेक्ट्रोड केबल अलग रखें। ESP32 और Uno के अलग पोर्ट जाँचें। USB डेटा केबल लगाकर Pair ESP32 चुनें। दोनों एक ही निजी Wi-Fi पर रखें।",
        "इलेक्ट्रोड केबल वेगळी ठेवा. ESP32 आणि Uno चे पोर्ट स्वतंत्र आहेत का ते पाहा. USB डेटा केबल वापरून Pair ESP32 निवडा. एकच खाजगी Wi-Fi वापरा."),
    "ecg": (
        "An ECG records the heart’s electrical activity over time. This prototype shows one signal channel. It cannot measure blood pressure or confirm that your heart is healthy.",
        "ECG दिल की विद्युत गतिविधि दर्ज करता है। यह मॉडल एक सिग्नल दिखाता है। इससे ब्लड प्रेशर नहीं मापा जाता।",
        "ECG हृदयाची विद्युत क्रिया नोंदवतो. हा नमुना एक सिग्नल दाखवतो. यात रक्तदाब मोजला जात नाही."),
    "replay": (
        "Open Patient history, choose View graph, then CSV samples. In Replay lab, open that CSV to inspect the recording. Freeze pauses the displayed trace while recording continues.",
        "Patient history में View graph चुनें और CSV samples डाउनलोड करें। Replay lab में वही फ़ाइल खोलें। Freeze से केवल ग्राफ रुकता है।",
        "Patient history मध्ये View graph निवडा आणि CSV samples डाउनलोड करा. Replay lab मध्ये ती फाइल उघडा. Freeze फक्त आलेख थांबवतो."),
    "filter": (
        "Raw ADC counts are the digitized input. Filtered samples are processed by the ESP32 to reduce unwanted variation. Choose Raw in Signal Studio to compare both traces on one scale.",
        "Raw ADC सेंसर के डिजिटल मान हैं। फ़िल्टर कुछ शोर कम करता है। Signal Studio में Raw चुनकर दोनों ग्राफ देखें।",
        "Raw ADC म्हणजे सेन्सरची डिजिटल मोजमापे. फिल्टर काही गोंगाट कमी करतो. Signal Studio मध्ये Raw निवडून दोन्ही आलेख पाहा."),
    "clock": ("Laptop time", "लैपटॉप का समय", "लॅपटॉपवरील वेळ"),
}

def features(text):
    tokens = re.findall(r"[a-z0-9\u0900-\u097f]+", unicodedata.normalize("NFKC", text.casefold()))
    counts = Counter()
    for token in tokens:
        if token in {"why","does","my","the","what","in","do","of","it","is","a","and","how","can","for","i","please"}:
            continue
        counts[token] += 2
        padded = "^"+token+"$"
        counts.update("#"+padded[i:i+3] for i in range(len(padded)-2))
    return counts


def unit(counts):
    norm = math.sqrt(sum(v*v for v in counts.values())) or 1
    return {k:v/norm for k,v in counts.items()}


@lru_cache(maxsize=1)
def train():
    docs = [(label,features(row)) for label,rows in TRAIN.items() for row in rows.split("|")]
    df = Counter(key for _,doc in docs for key in doc)
    idf = {key:1+math.log((1+len(docs))/(1+n)) for key,n in df.items()}
    vectors = [(label,unit({k:v*idf[k] for k,v in doc.items()})) for label,doc in docs]
    return idf, vectors


def urgent(text):
    # Conservative keyword notice, never a triage or diagnostic result.
    return bool(re.search(r"chest (pain|pressure|tightness|discomfort)|pain in (my |the )?chest|"
                          r"(can.t|cannot|unable to) breathe|trouble breathing|shortness of breath|"
                          r"passed out|fainting|unresponsive|heart attack|electric shock|"
                          r"सीने में दर्द|छाती में दर्द|छातीत दुख|श्वास घेता येत नाही|सांस नहीं|बेहोश",
                          text.casefold()))


def classify(text):
    if urgent(text):
        return None
    idf, vectors = train()
    q = unit({k:v*idf.get(k,3) for k,v in features(text).items()})
    scores = Counter()
    for label,vector in vectors:
        score = sum(q.get(k,0)*v for k,v in vector.items())
        scores[label] = max(scores[label],score)
    (label,first),(_,second) = scores.most_common(2)
    return label if first >= .32 and first-second >= .045 else None


def warning(language):
    return {"English":"If these symptoms are happening now, get emergency medical help immediately. Do not wait for the app or a reading.",
            "Hindi":"अगर ये लक्षण अभी हैं, तो तुरंत स्थानीय आपातकालीन चिकित्सा सेवा से संपर्क करें। ऐप या रीडिंग का इंतज़ार न करें।",
            "Marathi":"ही लक्षणे आत्ता असल्यास तातडीने स्थानिक आपत्कालीन वैद्यकीय मदत घ्या. अ‍ॅप किंवा मोजमापाची वाट पाहू नका."}[language]


def explain(question, language, clock):
    label = classify(question)
    if not label:
        return ""
    index = {"English":0,"Hindi":1,"Marathi":2}[language]
    tip = TEXT[label][index]
    if label == "clock":
        tip += " · "+datetime.fromisoformat(clock["local_time"]).strftime("%d %b %Y, %I:%M %p %z")
    return tip


def fallback(language):
    return {"English":"I couldn’t get a model response or match this to a guide topic. Try asking about BPM, RR, signal quality, Wi-Fi, replay or sampling. I can’t evaluate symptoms.",
            "Hindi":"मॉडल का जवाब नहीं मिला। BPM, RR, सिग्नल, Wi-Fi या रिकॉर्डिंग के बारे में पूछें। मैं लक्षणों का मूल्यांकन नहीं कर सकता।",
            "Marathi":"मॉडेलकडून उत्तर आले नाही. BPM, RR, सिग्नल, Wi-Fi किंवा रेकॉर्डिंगबद्दल विचारा. मी लक्षणांचे मूल्यमापन करू शकत नाही."}[language]


def snapshot(data, language):
    def fmt(field):
        return "—" if data.get(field) is None else str(data[field])
    values = (f"BPM {fmt('firmware_reported_bpm')} · RR (ms) {fmt('firmware_reported_rr_ms')} · "
              f"SQI (%) {fmt('firmware_reported_quality_score_0_to_100')} · {fmt('sample_rate_hz')} Hz")
    return values+"\n\n"+explain("beats per minute",language,{})+"\n"+explain("signal quality percent",language,{})
