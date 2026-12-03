# BG Career Xpress — टेक्स्ट से क्विज़ वीडियो

प्रश्न paste करें → आवाज़ वाला वीडियो (5 सेकंड टाइमर + सही उत्तर + व्याख्या) → YouTube (unlisted) → Telegram सूचना।
सब कुछ GitHub Actions पर चलता है।

## वीडियो कैसे बनाएँ
1. **Actions → Quiz Text to Video → Run workflow** खोलें।
2. **quiz_text** बॉक्स में पूरे प्रश्न paste करें (Enter/लाइनें मिट जाएँ तो भी चलेगा)।
3. **voice** में `kokoro+madhur` (default), `kokoro` (hm_omega) या `madhur` (hi-IN-MadhurNeural) चुनें।
   `kokoro+madhur`: Kokoro रुके तो वहीं से Madhur। प्रश्न 10-10 के हिस्सों में अलग-अलग मशीनों पर बनते हैं, आख़िर में जुड़कर एक वीडियो बनता है।
4. **title** खाली छोड़ें तो टेक्स्ट की पहली लाइन वीडियो का शीर्षक बनेगी।
5. **privacy**: `unlisted` (default), `private`, `public`, या `upload-nahi` (सिर्फ़ वीडियो फ़ाइल)।
6. **Run workflow** दबाएँ। run की **Summary** में दिखेगा कि कितने प्रश्न पढ़े गए; वीडियो फ़ाइल **Artifacts** में भी मिलेगी।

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
1. प्रश्न + 4 विकल्प (आवाज़ पढ़ती है; प्रश्न संख्या नहीं बोली जाती, ब्रैकेट वाली अंग्रेज़ी भी नहीं)
2. 5 सेकंड टाइमर
3. सही विकल्प हरा + "सही उत्तर है विकल्प …"
4. **व्याख्या हो तो दूसरी स्लाइड** — व्याख्या दिखती और बोली जाती है; न हो तो सीधे अगला प्रश्न।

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
`channel`, `countdown_seconds`, `kokoro_speed`, `edge_voice`, `privacy`, `playlist_id`, `outro_text`, `tags`, `hashtags`।

## लोकल टेस्ट
```
python scripts/parse_quiz.py quiz.txt                       # सिर्फ़ जाँच: कौन-से प्रश्न पढ़े गए
python scripts/make_video.py --work work/test --text-file quiz.txt --voice kokoro
```
