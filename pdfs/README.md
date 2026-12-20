# PDF यहाँ डालें

**Add file → Upload files → Commit changes**। एक साथ चाहे जितनी किताबें डालें: नाम के क्रम में पहली 2 चालू रहती हैं (बारी-बारी से सवाल बनते हैं), बाकी बैकअप में; कोई खत्म हो तो अगली अपने-आप आ जाती है। नाम में पहले नंबर रखकर क्रम तय करें, जैसे `1_Railway.pdf`, `2_Polity.pdf`। काम अपने-आप शुरू होगा (Actions → PDF से प्रश्न)। एक बार में 25-30 प्रश्न की एक फ़ाइल बनती है।
काम रुक जाए तो वहीं **Run workflow** दबाएँ, बॉक्स खाली छोड़ दें।

## 25 MB से बड़ी PDF (Release से)
GitHub वेबसाइट से 25 MB तक ही फ़ाइल चढ़ती है। बड़ी PDF ऐसे डालें:
1. **Releases → Draft a new release** → Tag में कोई नाम (जैसे `pdfs`) → PDF को नीचे *attach binaries* में डालें → **Publish release** (draft रहने पर link काम नहीं करता)।
2. Publish के बाद PDF के नाम पर **right click → Copy link address**।
3. `pdfs/` में एक नई फ़ाइल बनाएँ, जैसे `2_Polity.url`, और उसमें सिर्फ़ वही link चिपका दें। बाकी किताबों की तरह नाम का क्रम और बारी-बारी चलेगा। किताब पूरी होने पर यह `.url` फ़ाइल हट जाएगी (Release पर PDF रहेगी)।


## अपना title (.url फ़ाइल में)
`.url` फ़ाइल की **पहली लाइन** में PDF का link और **दूसरी लाइन** में title लिखें:

```
https://github.com/.../book.pdf
शीर्षक: RRB General Knowledge Hindi | Railway Foundation Course
```
हर वीडियो का नाम बनेगा: `RRB General Knowledge Hindi | Railway Foundation Course | part 1`, `... | part 2` …
दूसरी लाइन न हो तो title फ़ाइल के नाम से बनता है (`- भाग N`)।
