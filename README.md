# BG Career Xpress — टेक्स्ट से क्विज़ वीडियो

प्रश्न paste करें → आवाज़ वाला वीडियो (5 सेकंड टाइमर + सही उत्तर + व्याख्या) → YouTube (unlisted) → Telegram सूचना।
सब कुछ GitHub Actions पर चलता है।

## वीडियो कैसे बनाएँ
1. **Actions → Quiz Text to Video → Run workflow** खोलें।
2. **quiz_text** बॉक्स में पूरे प्रश्न paste करें (Enter/लाइनें मिट जाएँ तो भी चलेगा)।
3. **voice** में `kokoro+madhur` (default), `kokoro` (hm_omega) या `madhur` (hi-IN-MadhurNeural) चुनें।
   `kokoro+madhur`: Kokoro रुके तो वहीं से Madhur। प्रश्न 5-5 के हिस्सों में अलग-अलग मशीनों पर बनते हैं, आख़िर में जुड़कर एक वीडियो बनता है।
4. **title** खाली छोड़ें तो टेक्स्ट की पहली लाइन वीडियो का शीर्षक बनेगी।
5. **privacy**: `unlisted` (default), `private`, `public`, या `upload-nahi` (सिर्फ़ वीडियो फ़ाइल)।
6. **Run workflow** दबाएँ। run की **Summary** में दिखेगा कि कितने प्रश्न पढ़े गए; वीडियो फ़ाइल **Artifacts** में भी मिलेगी।

## रोज़ 4 वीडियो अपने-आप (कतार)
`queue/` folder में हर वीडियो की एक `.txt` फ़ाइल डालें। **Auto Quiz** workflow रोज़ लगभग
05:47, 11:47, 15:47 और 18:47 (IST) पर अगली फ़ाइल उठाकर वीडियो बनाता और अपलोड करता है
(GitHub कभी-कभी देर से शुरू करता है; वीडियो बनने में भी समय लगता है)।
- अभी परखने के लिए: **Actions → Auto Quiz (कतार) → Run workflow**
- public करना हो: `config.json` में `"auto_privacy": "public"`
- समय बदलना हो: `.github/workflows/auto-quiz.yml` की `cron` लाइनें (UTC में)

## साप्ताहिक मैराथन क्लास
हर रविवार रात 2 बजे (IST) पिछले 7 दिन के `done/` से 100 प्रश्नों का एक लंबा वीडियो बनता है और 11:00 बजे public होता है। हाथ से: **Actions → साप्ताहिक मैराथन → Run workflow** (गिनती बदल सकते हैं)। AI नहीं लगता, Telegram पर पोल नहीं जाते। चुने हुए प्रश्न `marathon/` में रहते हैं।

## Practice website (offline भी)
https://bgsarkariresult.github.io/BGCareerXpress/practice/
एक बार net से खोलें, फिर browser के menu से **Add to Home screen / Install app** करें; उसके बाद बिना net के चलती है। नए प्रश्न net पर खोलने पर अपने-आप आते हैं। दोहराए प्रश्न हटाए नहीं जाते; उन पर ⭐ Most Important लगता है, और मैराथन में वे पहले लिए जाते हैं (एक वीडियो में एक बार)। प्रश्न deploy के समय `done/` से बनते हैं (`scripts/quiz_bank.py`)।

## PDF से प्रश्न अपने-आप
**सबसे आसान:** `pdfs/` folder खोलें → **Add file → Upload files** → PDF डालें → **Commit changes**। काम अपने-आप शुरू होगा; फ़ाइल का नाम शीर्षक बनेगा।
एक बार में सिर्फ़ **25-30 प्रश्न** की एक फ़ाइल बनती है। कतार खाली होने पर अगली अपने-आप बनती है (दिन में 4 बार जाँच); तुरंत चाहिए तो **Run workflow** दबाएँ, बॉक्स खाली छोड़कर।
कहाँ तक पढ़ा, यह `pdfs/progress.json` में रहता है। किताब ख़त्म होने पर PDF हट जाती है।
browser से 25 MB तक की फ़ाइल ही upload होती है।

⚠️ repo public है: PDF कोई भी download कर सकता है, और हटाने के बाद भी git history में रहती है।

**सिर्फ़ कुछ pages:** **Actions → PDF से प्रश्न → Run workflow** में Google Drive link (Share: *Anyone with the link*), pages (जैसे `5-30`) और शीर्षक दें।
- हर page OCR से पढ़ा जाता है; सिर्फ़ शक वाले pages की तस्वीर Gemini को जाती है। AI उत्तर खुद हल नहीं करता।
- साफ़ प्रश्न `queue/` में (वहाँ से **Auto Quiz** वीडियो बनाता है), अधूरे प्रश्न `review/` में।
- पहले secret `GEMINI_API_KEY` डालें। उसके बिना सिर्फ़ OCR वाले साफ़ प्रश्न आएँगे।
- Gemini limit पर काम रुके तो बाद में वही link और pages देकर दोबारा चलाएँ; हो चुके pages दोबारा नहीं जाते।
- एक बार पूरा हो चुका काम दोबारा न चलाएँ, नहीं तो वही प्रश्न फिर कतार में आएँगे।
- पहली बार 5-10 pages चलाकर `queue/` की फ़ाइल किताब से मिला लें; OCR में वर्तनी की छोटी गलती रह सकती है।

## टेक्स्ट का format
```
जीवों में जनन (व्याख्या सहित)
1. प्रजातियों की आबादी की स्थिरता के लिए उत्तरदायी प्रक्रिया का चयन कीजिए।
(a) उत्परिवर्तन
(b) प्रजनन
(c) विकास
(d) विविधता
सही उत्तर: (b) प्रजनन
व्याख्या: प्रजनन एक जैविक प्रक्रिया है ...
2. ...
```
- विकल्प `(a)` `a)` `A)` `(क)` — कोई भी चलेगा; एक लाइन में `विकल्प: A) ..., B) ...` भी चलेगा।
- `प्रश्न:` लिखा हो तो उससे पहले वाला हिस्सा छोटे heading की तरह दिखेगा।
- उत्तर: `सही उत्तर:` या `उत्तर:` — अक्षर `(b)` / `B` या विकल्प का पूरा टेक्स्ट।
- `व्याख्या:` वैकल्पिक है।

## वीडियो में हर प्रश्न
1. प्रश्न + 4 विकल्प — आवाज़: "प्रश्न… विकल्प ये हैं। ए, …। बी, …। सी, …। डी, …।" (प्रश्न संख्या नहीं बोली जाती)
2. 5 सेकंड टाइमर — घटता हुआ घेरा, आख़िरी 2 सेकंड लाल
3. सही विकल्प हरा + "सही उत्तर है विकल्प …"
4. **व्याख्या हो तो अगली स्लाइड** — "व्याख्या ये रही। …"; लंबी व्याख्या अपने-आप 2-3 स्लाइड में बँट जाती है। न हो तो सीधे अगला प्रश्न।

## उच्चारण
- अंग्रेज़ी के बड़े अक्षर अक्षर-अक्षर बोले जाते हैं: RBI → आर बी आई, H2O → एच 2 ओ, विटामिन C → विटामिन सी।
- ISRO, NASA, UNESCO, SEBI, AIIMS जैसे शब्द नाम की तरह बोले जाते हैं (सूची `scripts/make_video.py` में `ACRONYM_WORDS`)।
- अपनी सूची `config.json` के `"pronounce"` में जोड़ें: `"लिखा हुआ": "ऐसे बोलो"`, जैसे `"ई.पू.": "ईसा पूर्व"`।

## बीच में रुक जाए तो
हर बना हुआ प्रश्न सेव (cache) होता है। run fail हो तो **Re-run all jobs** दबाएँ, या वही टेक्स्ट और वही voice दोबारा paste करके चलाएँ —
जो प्रश्न बन चुके हैं वे दोबारा नहीं बनेंगे, काम वहीं से शुरू होगा। वीडियो पहले ही अपलोड हो चुका हो तो दोबारा अपलोड नहीं होगा।
किसी प्रश्न का format गलत हो तो वह छोड़ दिया जाता है और Summary में चेतावनी दिखती है।

## Secrets (Settings → Secrets and variables → Actions)
| नाम | क्या डालें |
|---|---|
| `YT_CLIENT` | Google Cloud से डाउनलोड हुई `client_secret_....json` फ़ाइल का **पूरा text** |
| `YT_TOKEN` | `token.json` का **पूरा text** (या सिर्फ़ refresh token) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram सूचना के लिए (वैकल्पिक) |

`YT_CLIENT`/`YT_TOKEN` की जगह अलग-अलग `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` भी चलेंगे।

## सेटिंग्स — `config.json`
`gemini_models` (PDF वाले काम का मॉडल क्रम), `channel`, `countdown_seconds`, `pronounce`, `kokoro_speed`, `edge_voice`, `privacy`, `playlist_id`, `outro_text`, `tags`, `hashtags`।

## लोकल टेस्ट
```
python scripts/parse_quiz.py quiz.txt                       # सिर्फ़ जाँच: कौन-से प्रश्न पढ़े गए
python scripts/make_video.py --work work/test --text-file quiz.txt --voice kokoro
```

## YouTube title, tags, playlist
- title, विवरण, tags, hashtags विषय के हिसाब से बनते हैं (`scripts/youtube_meta.py`)।
- हर PDF के भाग एक playlist में जुड़ते हैं। इसके लिए YT_TOKEN में `youtube` या `youtube.force-ssl` scope चाहिए।

## थंबनेल
एक PDF के सभी भागों पर एक ही डिज़ाइन रहता है; 4 डिज़ाइन में से वह किताब के नाम से तय होता है (`scripts/thumbnail.py`)।
- ट्रेन फ़ोटो: `assets/trains/`
- `config.json`: `thumb_exam`, `thumb_year`, `thumb_line`, `thumb_design` (0 = किताब के नाम से, 1-4 = हर किताब पर वही)

---

# रिपो का ढाँचा (बॉट के लिए संदर्भ)

पूरा चैनल इसी रिपो में चलता है: **PDF → प्रश्न → क्विज़ वीडियो → YouTube → Telegram पोल + Shorts**।

## Workflows

| Workflow | कब | क्या करता है |
|---|---|---|
| `pdf-questions.yml` (PDF से प्रश्न) | रोज़ 4 बार (IST 04:47, 10:47, 14:47, 17:47) या हाथ से | `scripts/pdf_to_queue.py`: `pdfs/` से 25–30 प्रश्न → `queue/`; अधूरे `review/` में |
| `auto-quiz.yml` (Auto Quiz) | रोज़ 4 बार, बाहरी ट्रिगर से (workflow में सिर्फ़ `workflow_dispatch` है, cron नहीं) या हाथ से | `queue/` की अगली फ़ाइल → वीडियो → YouTube; सफल पर `done/`, गलत format या 3 बार फ़ेल पर `failed/` |
| `quiz-video.yml` | हाथ से | टेक्स्ट paste करके वीडियो (ऊपर "वीडियो कैसे बनाएँ") |
| `auto-short.yml` | बाहरी ट्रिगर से (cron नहीं) या हाथ से | पुराने public वीडियो के 1 सवाल से Short → **Buffer** (Instagram/Facebook/TikTok; YouTube पर नहीं)। secret `BUFFER_API_KEY` न हो तो कुछ नहीं बनता |
| `series.yml` (रोज़ 6 बजे सीरीज़) | रोज़ 15:10 और 20:10 IST या हाथ से | `series/ntpc-ca/` का अगला पार्ट (50 प्रश्न) → अगले सुबह 6:00 public; हो चुका पार्ट `done/` में; Telegram पर आधे प्रश्न 07:15 और आधे 14:00 (`TG_SPLIT`) |
| `tg-quiz.yml` | बाहरी Worker वीडियो public होने के समय; और 07:15 IST पर cron | वीडियो के सवाल Telegram group में क्विज़ पोल |
| `tg-backfill.yml` | हाथ से, एक बार | पुराने वीडियो के पोल (पहले `send=false` से जाँच) |
| `static.yml` | push / हाथ से | GitHub Pages |

## YouTube slots (IST, `YT_SCHEDULE_TIMES`)

- क्विज़ वीडियो: 08:00, 18:00 (`auto-quiz.yml`)
- Shorts (Buffer): 12:00, 20:00 (`auto-short.yml`)
- Current Affairs सीरीज़: 06:00 (`series.yml`)
- वीडियो private अपलोड होकर slot पर public होता है; भरे slot `yt_slots/` में फ़ाइल बनकर रहते हैं।

## scripts/

`pdf_to_queue.py`, `ocr_mcq.py` (PDF/OCR → प्रश्न), `parse_quiz.py`, `make_video.py`, `make_short.py`, `upload.py`, `upload_buffer.py`, `book_series.py` (साफ़ टेक्स्ट वाली PDF → पार्ट), `youtube_meta.py`, `thumbnail.py`, `auto_queue.py` (queue/done/failed), `quiz_stock.py`, `shorts_stock.py`, `yt_schedule.py`, `tg_quiz.py`, `tg_backfill.py`, `notify.py`, `common.py`। `tests/` में परीक्षण हैं।

## State फ़ाइलें (बॉट खुद बदलता है)

`quiz_history.json`, `shorts_history.json`, `tg_queue.json`, `tg_backfill*.json`, `pdfs/progress.json`, `yt_slots/`, `queue/`, `done/`, `failed/`, `review/`

## Secrets (सिर्फ़ नाम)

`YT_CLIENT`, `YT_TOKEN` (या `YT_CLIENT_ID`/`YT_CLIENT_SECRET`/`YT_REFRESH_TOKEN`), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TG_QUIZ_BOT_TOKEN`, `TG_QUIZ_CHAT_ID`, `GEMINI_API_KEY`, `GEMINI_API_KEY_2/3`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `BUFFER_API_KEY`

## समस्या आए तो

- `invalid_grant`: YouTube token एक्सपायर; नया `YT_TOKEN` बनाएँ।
- Gemini/Groq limit पर PDF का काम रुके तो बाद में वही workflow फिर चलाएँ; हो चुके pages दोबारा नहीं जाते।
- `review/` की फ़ाइलों के प्रश्न अधूरे हैं; हाथ से ठीक करके `queue/` में डालें।

## रोज़ 6 बजे वाली सीरीज़

`series/ntpc-ca/series.json` में title और प्रति पार्ट प्रश्न। 500 प्रश्न = 10 पार्ट। थंबनेल `assets/thumbs/ntpc_ca.jpg`, बॉक्स की जगह `config.json` → `fixed_thumbs`। नई PDF से पार्ट: `python scripts/book_series.py build book.pdf series/ntpc-ca` (सिर्फ़ "(a)…(d), ✔ उत्तर:, तथ्य:" वाले format के लिए; पुराने `done/` पार्ट पहले देख लें)।

वीडियो delete किए बिना private करना (public होने का समय भी हटता है): **Actions → वीडियो private करें** (`yt-private.yml`)।

## Title Doctor

`title-doctor.yml` दिन में 4 बार: 24-72 घंटे पुराने, 50 से कम views वाले public वीडियो का title एक बार बदलता है, 48 घंटे बाद views की रिपोर्ट (200+ सफल)। 7-14 दिन पुराने वीडियो पर अब भी 200 से कम views हों तो सिर्फ़ रविवार को title एक बार और बदलता है। रिकॉर्ड `title_state.json` में (BG Automation dashboard में दिखता है)। सिर्फ़ सुझाव चाहिए तो repo variable `TITLE_DOCTOR_MODE` = `dry`। `YT_TOKEN` में `youtube` permission चाहिए (`get_token.py`)।

## काम का इतिहास

- 2026-12-22: README में रिपो का ढाँचा जोड़ा (कोड पढ़कर)।
- 2026-12-22: PDF से प्रश्न workflow में `pillow` install जोड़ा (इसके बिना page के कॉलम अलग नहीं कटते थे)।
- 2026-12-22: Groq/OpenRouter को सिर्फ़ text वाला अनुरोध अब string में जाता है, और तस्वीर वाले काम से `gpt-oss` मॉडल हटाए (`messages[0].content must be a string` error)।
- 2026-12-23: OCR जाँच (`ocr-test.yml`, `scripts/ocr_compare.py`, `scripts/lipi_try.py`, सिर्फ़ जाँच के लिए): RRB की बड़ी PDF में टेक्स्ट की परत है पर फ़ॉन्ट पुराना `APS-DV-Priyanka` है (कॉपी करने पर उलटे-पुलटे अक्षर; अंग्रेज़ी, अंक, (a)(b)(c)(d), परीक्षा-नाम सही निकलते हैं)। Tesseract हिंदी (hin) इस किताब पर कमज़ोर; PaddleOCR और Surya इस runner पर नहीं चले; `lipi-aparsoft` के chanakya/krutidev दोनों इस फ़ॉन्ट पर बेकार निकले। आगे का रास्ता: APS-DV का अपना बदलाव-नक्शा बनाना (तय नहीं हुआ)।
- 2026-12-23: `scripts/apsdv.js` (APS-DV पुराने फ़ॉन्ट का टेक्स्ट -> Unicode हिंदी, मूल कोड DeepSeek/Grok से, मैंने असली PDF पर जाँचकर बचे अक्षर जोड़े)। `scripts/apsdv_check.py` + `apsdv-test.yml` से किताब के 80 पन्नों पर जाँच: बचे अजीब अक्षर 1081 -> 140, पेज 11 का हिंदी लगभग पूरा सही। अभी बॉट (`pdf_to_queue.py`) में जुड़ा नहीं है। वही टूल BG Tools वेबसाइट में `pdf-tools/aps-dv-hindi-converter/` पर जोड़ा। फ़ॉन्ट-चित्र निकालने के लिए `apsdv-font.yml` + `scripts/apsdv_font.py` भी रखा है (अभी चलाया नहीं)।
- 2026-12-23: बॉट में APS-DV text layer जुड़ा: `scripts/apsdv_text.py` हर पन्ने का टेक्स्ट PDF की परत से निकालकर (कॉलम बाएँ-फिर-दाएँ) `apsdv.js` से Unicode बनाता है; `pdf_to_queue.py` का `ocr_page` पहले इसे आज़माता है, पन्ना बहुत गड़बड़ हो या फ़ॉन्ट APS-DV न हो तो पहले की तरह OCR। `ocr_mcq.py` में विकल्प/व्याख्या से परीक्षा-नाम और पन्ने की पंक्तियाँ (YCT, click here…) हटाने की `drop_noise` जोड़ी। पन्ने 11-40 की जाँच: 252 प्रश्न, 246 साफ़, 6 शक वाले। `pdf-questions.yml` में `pymupdf` install जुड़ा।
- 2026-12-23: ApnaTest वाली किताब (pdfs/1_…, 635 पन्ने; प्रश्न एक जगह, उत्तर/व्याख्या अध्याय के आगे के पन्नों में, text layer की मात्राएँ टूटी) के लिए `scripts/apnatest.py`: पन्नों के प्रकार (प्रश्न 232, उत्तर 398) और उत्तर-नक्शा (अध्याय, नंबर)->अक्षर text layer से; प्रश्न तस्वीर के दो कॉलम काटकर Tesseract (`tessdata_best` hin+eng, workflow में उतरता है) से; परीक्षा-टैग बक्सा सफ़ेद, प्रश्न-नंबर और साल (गिरा '1') text layer से सुधारे। जाँच (पन्ने 3, 52, 100, 200): 45 में 34 प्रश्न बिना AI के साफ़। जो शक वाले बचें, सिर्फ़ उन पन्नों पर Gemini (तस्वीर से प्रश्न-विकल्प), उत्तर हमेशा किताब के उत्तर-पन्नों से। `pdf_to_queue.extract` पहले APS-DV text layer, फिर ApnaTest पहचानता है। `apna-test.yml`, `book-look.yml` सिर्फ़ जाँच के लिए। व्याख्या अभी भी `add_explanations` (AI, सिर्फ़ text) से बनती है; किताब के उत्तर-पन्नों की व्याख्या सीधे लेना आगे का काम।
- 2026-12-24: तस्वीर वाली स्लाइड-PDF (जैसे Jeet Rana Current Affairs: 193 स्लाइड, text नहीं) के लिए `scripts/imgdeck.py`: प्रश्न-स्लाइड ("Q- …", A) B) C) D)) के बाद की "Answer: B) …" स्लाइड से उत्तर और व्याख्या (उत्तर छपा हुआ है, हाथ का गोला नहीं पढ़ते); हाथ की नीली/हरी स्याही सफ़ेद करके OCR; उत्तर का अक्षर OCR में बिगड़ता है (B->8, D->0) इसलिए विकल्प के शब्द से मिलाकर चुनते हैं। प्रश्न '?' पर खत्म न हो या विकल्प टूटे हों तो उसी स्लाइड पर Gemini (उत्तर किताब का ही रहता है)। `pdf_to_queue.extract` में `is_image_deck` पहचान (चौड़े पन्ने + text नहीं)। लोकल जाँच (साधारण tessdata, पन्ने 10-60): 13 में 10 साफ़; Actions में `tessdata_best` से बेहतर होना चाहिए, असली PDF के साथ रन बाकी (PDF अभी रिपो में नहीं)। workflow में `numpy` जुड़ा।
- 2026-12-24: Title Doctor जोड़ा।
- 2026-12-24: Gemini मॉडल का नया क्रम: `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.6-flash`। PDF के काम में क्रम `config.json` के `gemini_models` में (पहले `gemini-flash-latest`), Title Doctor में `GEMINI_MODELS`। एक मॉडल सारी keys पर, फिर अगला। तस्वीर से हिंदी पढ़ने में lite की गुणवत्ता असली PDF पर अभी जाँची नहीं; कमज़ोर लगे तो `gemini-3.6-flash` को सबसे आगे रखें।
- 2026-12-24: Groq को एक अनुरोध में ज़्यादा से ज़्यादा 3 तस्वीर; ज़्यादा हों तो page पूरे रखकर कई अनुरोधों में (`Too many images provided` error)।
- 2026-12-24: साप्ताहिक मैराथन (`marathon.yml`) और offline practice website (`practice/`) जोड़ी; दोनों `scripts/quiz_bank.py` से `done/` के प्रश्न लेते हैं।
- 2026-12-24: website और मैराथन में दोहराए प्रश्न अब हटते नहीं, ⭐ Most Important के रूप में दिखते हैं।
- 2026-12-25: Shorts रोज़ 2 (पब्लिश 12:00 और 20:00), 7 दिन का स्टॉक 14, रोज़ ज़्यादा से ज़्यादा 2।
- 2026-12-25: Google OAuth consent screen के लिए `privacy.html` और `terms.html` जोड़े; `index.html` (home page) में ऐप का परिचय और दोनों के link।
- 2026-12-25: Title Doctor अब दिन में 4 बार चलता है (IST 05:53, 11:53, 17:53, 23:53)।
- 2026-12-26: रोज़ सुबह 6 बजे वाली Current Affairs Marathon सीरीज़ (`series.yml`, 10 पार्ट, अपना थंबनेल)। Shorts अब YouTube के बजाय Buffer पर (`upload_buffer.py`; असली Buffer key से अभी जाँचा नहीं)।
- 2026-12-26: `upload.py` में playlist जोड़ते समय `409 alreadyExists` आने पर अब पहले जाँच होती है कि वीडियो जुड़ा या नहीं, और न जुड़ा हो तो कुल 4 बार तक कोशिश होती है।
- 2026-12-26: Playlists unlisted बन रही थीं (चैनल पर नहीं दिखती थीं) और वीडियो जोड़ते समय 409 आता था। अब नई playlist public बनती है, 409 पर जाँचकर दोबारा कोशिश होती है। पुरानी ठीक करने के लिए **Actions → Playlist जाँच** (`playlist.yml`, `scripts/playlist_fix.py`): `check` सिर्फ़ दिखाता है, `fix` public करके छूटे वीडियो जोड़ता है।
- 2026-12-27: रोज़ YouTube token जाँच जोड़ी (`yt-check.yml`)।
- 2026-12-27: Title Doctor में 7 दिन वाली जाँच जोड़ी (200 से कम views)। हर नए public वीडियो पर सवाल वाला comment (`ai-agent` रेपो का `comment_bot.py`, इसी workflow में; बंद करने को repo variable `COMMENT_BOT` = `off`)। comment तभी चलेगा जब token में `youtube.force-ssl` हो (`get_token.py` से नया token)। नकली डेटा से टेस्ट; असली रन पर जाँच बाकी।
- 2026-12-27: Title Doctor का 7 दिन वाला बदलाव अब सिर्फ़ रविवार (IST) को; 1, 24, 48 घंटे वाले पहले जैसे। नकली तारीखों से टेस्ट।
- 2026-12-28: सीरीज़ upload के बाद `tg_queue.json` commit में नहीं था, इसलिए हालत सेव फ़ेल होती थी और भाग 3 दो बार upload हुआ; ठीक किया। भाग 3 की दूसरी कॉपी private की। सीरीज़ के Telegram प्रश्न अब 25 + 25 (08:00, 14:00); भाग 1-2 के छूटे प्रश्न सूची में जोड़े। `yt-private.yml` जोड़ा।
- 2026-12-28: करंट अफेयर्स के Telegram प्रश्नों का पहला समय 08:00 से 07:15 किया; `tg-quiz.yml` में 07:15 का cron जोड़ा (cron वाली run में पुराने वीडियो के पोल नहीं जाते)।
- 2026-12-29: Title Doctor अब "Test & Compare" वाले वीडियो को छोड़कर आगे बढ़ता है (पहले पूरा रन fail होता था)।
- 2026-12-29: parse_quiz.py: प्रश्न नंबर 1000 से ऊपर होने पर प्रश्न आपस में जुड़ जाते थे, ठीक किया।
