# BG Career Xpress - किताब से क्विज़ वीडियो

PDF किताब -> प्रश्न (4 विकल्प) -> टाइमर और आवाज़ वाला वीडियो (हर ~60 मिनट का) -> Telegram सूचना -> YouTube।
सब कुछ GitHub Actions पर चलता है।

## फ़ोटो से वीडियो (सिर्फ़ पेज की फ़ोटो डालें)

1. [pages/set1 में अपलोड करें](https://github.com/bgsarkariresult/bgcareerxpress/upload/main/pages/set1) -> पेज की फ़ोटो (या PDF) चुनें -> **Commit changes**।
   - एक सेट की सभी फ़ोटो (उत्तर-कुंजी वाला पेज भी) **एक साथ** डालें।
   - अगला सेट नए फ़ोल्डर में रखें, जैसे `pages/set2/` (फ़ाइल नाम से पहले `set2/` लिखें)।
   - फ़ोटो के नाम क्रम में रखें: `1.jpg`, `2.jpg` ...
2. **Actions -> Photo to Video** अपने आप चलेगा।
3. सभी उत्तर मिल गए तो वीडियो run के **Artifacts** में मिलेगा।
4. कोई उत्तर न मिले तो वीडियो रुक जाएगा। `sets/set1/questions.csv` खोलें, पेंसिल बटन दबाएँ, `answer` में A/B/C/D लिखें और Commit करें। वीडियो अपने आप बनेगा।

### questions.csv
| कॉलम | मतलब |
|---|---|
| `type` | `text` = टाइप किया प्रश्न, आवाज़ पूरा पढ़ेगी। `photo` = पेज से कटी तस्वीर, आवाज़ सिर्फ़ "स्क्रीन देखिए" और उत्तर बोलेगी |
| `question`, `A`-`D` | गलती सुधारें। `photo` वाले को पूरा सही करके `type` में `text` लिखें |
| `answer` | A, B, C या D |
| `speech` | तस्वीर वाले प्रश्न में आवाज़ जो पढ़ेगी (पेज से OCR किया साफ़ हिंदी पाठ)। गलत शब्द हो तो यहीं सुधारें; खाली छोड़ेंगे तो आवाज़ सिर्फ़ "स्क्रीन देखिए" बोलेगी |
| `check` | क्यों तस्वीर रखी गई (OCR पर शक) |

**प्रश्न के नीचे छपा `Ans.` बॉक्स:** अगर पेज पर हर प्रश्न के नीचे उत्तर/व्याख्या का बॉक्स है, तो उत्तर वाली स्लाइड में प्रश्न के साथ वह बॉक्स भी पेज से कटकर दिखेगा (`answer_photo` कॉलम)।

कोई प्रश्न नहीं चाहिए तो उसकी पंक्ति हटा दें। सेट दोबारा शुरू से पढ़ना हो तो `sets/<सेट>/` मिटाएँ।

**ध्यान रहे:** `text` वाले प्रश्न भी अपलोड से पहले जाँचें, OCR से गलती रह सकती है। सीधी, साफ़, ज़ूम घेरे के बिना फ़ोटो सबसे अच्छी रहती है। आवाज़: Kokoro `hm_omega` (`config.json` में `photo_voice_speed` से रफ़्तार बदलें)। यह repo public है, इसलिए डाली गई फ़ोटो सबको दिख सकती हैं।

## एक बार की तैयारी
1. इस पूरे फ़ोल्डर को अपने GitHub repo में डालें।
2. Repo -> Settings -> Actions -> General -> Workflow permissions -> **Read and write** चुनें।
3. Repo -> Settings -> Secrets and variables -> Actions -> **New repository secret**:
   | नाम | कहाँ से |
   |---|---|
   | `TELEGRAM_BOT_TOKEN` | Telegram में @BotFather -> /newbot |
   | `TELEGRAM_CHAT_ID` | अपने बॉट को एक संदेश भेजें, फिर `https://api.telegram.org/bot<TOKEN>/getUpdates` खोलकर `chat.id` देखें |
   | `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | नीचे "YouTube" देखें (सिर्फ़ अपलोड के लिए) |

## हर नई किताब/सेट के लिए
1. PDF को `books/` में डालें।
2. `jobs/ntpc_set01.json` की नकल बनाएँ और बदलें: `pdf`, `question_pages` (प्रश्न वाले पेज), `key_pages` (उत्तर-कुंजी का पेज), `count`, `title_prefix`, `topic`।
   फ़ाइल डालते ही प्रश्न अपने आप निकलने लगते हैं (Telegram पर सूचना आएगी)।
3. **जाँच:** `data/<job>/review.html` डाउनलोड करके खोलें। बाएँ किताब की तस्वीर है, दाएँ OCR का टेक्स्ट।
   - `mode = image` (डिफ़ॉल्ट): स्लाइड पर किताब की तस्वीर, हमेशा सही। **आवाज़ भी प्रश्न और चारों विकल्प पढ़ती है**, पर सिर्फ़ तब जब OCR टेक्स्ट पूरा और भरोसेमंद हो (वरना सिर्फ़ "स्क्रीन देखिए")। गलत OCR पढ़ा न जाए, इसलिए review.html में दाएँ का टेक्स्ट सुधारें; हर प्रश्न पर "आवाज़" से `read` (ज़रूर पढ़ो) या `short` (सिर्फ़ देखिए) चुन सकते हैं। यह सुविधा बंद करने के लिए `config.json` में `image_read_aloud` को `false` करें।
   - `mode = text`: सुंदर टेक्स्ट स्लाइड और पूरी आवाज़। इसके लिए प्रश्न/विकल्प सुधारकर mode बदलें।
   - **Download questions.json** दबाकर वही फ़ाइल `data/<job>/` में बदल दें।
4. Actions -> "Quiz Video" -> Run workflow -> `stage = render` (और अपलोड चाहिए तो `upload` टिक)।
   **`minutes`** में हर वीडियो की लंबाई चुनें: 10, 20, 30, 40, 50 या 60। प्रश्न बीच में नहीं कटते, इसलिए असली लंबाई थोड़ी कम-ज़्यादा हो सकती है। 100 प्रश्नों का कुल समय पूरे सेट पर निर्भर है; वह चुनी लंबाई से छोटा हो तो एक ही वीडियो बनेगा, बड़ा हो तो कई Part। ध्यान रहे: हर Part एक अपलोड है (1600 यूनिट), यानी रोज़ का कोटा लगभग 6 Part पर ख़त्म हो जाता है।
   `stage = full` में जाँच के बिना सब कुछ एक साथ चलता है।
5. वीडियो Telegram सूचना के बाद Actions run के **Artifacts** में मिलेगा।

## YouTube अपलोड की सेटिंग (एक बार)
1. console.cloud.google.com -> नया प्रोजेक्ट -> **YouTube Data API v3** चालू करें।
2. OAuth consent screen बनाएँ (External, खुद को Test user जोड़ें)। Credentials -> OAuth client ID -> **Desktop app** -> JSON डाउनलोड करें।
3. अपने कंप्यूटर पर: `pip install google-auth-oauthlib` फिर `python scripts/get_refresh_token.py client_secret.json`
   ब्राउज़र में अपने चैनल से अनुमति दें, तीनों मान secrets में जोड़ें।
4. **ज़रूरी बातें:**
   - अनऑडिटेड API प्रोजेक्ट से अपलोड हुए वीडियो YouTube ज़बरदस्ती **Private** कर देता है। पब्लिक चाहिए तो Google से API audit का आवेदन करना होगा (या वीडियो Studio में खुद पब्लिक करें)।
   - रोज़ का कोटा सीमित है: एक अपलोड = 1600 यूनिट, कोटा 10,000, यानी रोज़ लगभग 6 वीडियो।
   - कस्टम थंबनेल के लिए चैनल verified होना चाहिए।

## बदलाव कहाँ करें
- `config.json`: आवाज़ (`voice`), वीडियो की लंबाई (`video_minutes`, Actions में `minutes` चुनने पर यही बदल जाती है), टाइमर (`countdown_seconds`), चैनल का नाम।
- आवाज़ बदलने के लिए: `hi-IN-SwaraNeural` (महिला) या `hi-IN-MadhurNeural` (पुरुष)।
- स्लाइड का डिज़ाइन: `scripts/render.py` में `css()`। इंट्रो: `build_intro()`।

## कॉपीराइट
सिर्फ़ वही किताब/सामग्री डालें जिसका उपयोग करने की आपके पास अनुमति हो।


## Automatic PDF to Video (नया)

अब `books/` में नई PDF जोड़ते ही `BG Career Xpress — Auto PDF to Video` workflow अपने-आप चलेगा। PDF का नाम अपने-आप `jobs/` और `books/catalog/` में दर्ज होगा; PDF pages की संख्या workflow खुद पढ़ेगा, प्रश्न निकालेगा, वीडियो बनाएगा और Telegram पर मुख्य milestones, प्रश्नों का सारांश, तैयार Parts और upload की जानकारी भेजेगा; हर पेज का अलग Telegram संदेश नहीं भेजेगा। कोई Actions input भरने की जरूरत नहीं है। YouTube के तीनों Secrets मौजूद होने पर upload भी अपने-आप होगा; नहीं तो MP4 Actions के Artifacts में मिलेगा।

Manual scan के लिए Actions → `BG Career Xpress — Auto PDF to Video` → Run workflow दबाएँ; यह `books/` की सभी PDF देखेगा।


## Customize Settings और TTS सुरक्षा

- `upload.html` खोलकर GitHub PAT भरें। इसी पेज पर Voice (Hindi Male Madhur / Hindi Female Swara), Part Duration (Auto/10/20/30 मिनट), Countdown (3/5/10 सेकंड), Title, Description, YouTube Privacy और Auto Upload बदलकर `config.json` में सेव कर सकते हैं।
- Title/Description खाली रखने पर PDF के नाम और प्रश्न सीमा से अपने-आप बनाए जाएँगे। Template tokens: `{title}`, `{part}`, `{first}`, `{last}`, `{topic}`; Description में `{channel}` भी उपलब्ध है।
- Settings सेव करने के बाद अगली नई PDF पर ये लागू होंगी। PDF को दोबारा अपलोड करने की जरूरत नहीं।
- `Auto Upload = Off` होने पर वीडियो Artifact में बनेगा, YouTube पर नहीं जाएगा।
- `Auto Duration` प्रश्नों की संख्या के अनुसार 10/20/30 मिनट का Part लक्ष्य चुनता है।
- Edge TTS अब हर ऑडियो पर अधिकतम 5 प्रयास और audio-file validation करता है। सामान्य processing में TTS असफल होने पर silent audio नहीं डाली जाएगी; workflow error देगा, ताकि बिना आवाज़ वाला वीडियो गलती से तैयार न हो।
- YouTube OAuth के लिए केवल `https://www.googleapis.com/auth/youtube.upload` scope इस्तेमाल होता है। Scope बदलने के बाद नया refresh token उसी OAuth Client से बनाएँ और `YT_REFRESH_TOKEN` Secret अपडेट करें।
- नोट: YouTube API के un-audited projects पर YouTube वीडियो को Private कर सकता है, भले Privacy में Public चुना हो। Public/Unlisted की वास्तविक अनुमति Google/YouTube API project की स्थिति पर निर्भर करती है।
