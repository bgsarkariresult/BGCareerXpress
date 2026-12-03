# Text Quiz input

इस folder में अपनी quiz की `.txt` फ़ाइल डालें और Commit करें। फ़ाइल commit होते ही **Text Quiz to Video** workflow अपने-आप चलेगा।

## Format 1 — सीधे प्रश्न

पहली लाइन वीडियो का Title है। उसके बाद प्रश्न नंबर, चार विकल्प, उत्तर और वैकल्पिक व्याख्या लिखें:

```text
RRB Practice Set — सामान्य ज्ञान

1. भारत की राजधानी क्या है?
(A) मुंबई
(B) नई दिल्ली
(C) जयपुर
(D) भोपाल
सही उत्तर: (B)
व्याख्या: नई दिल्ली भारत की राजधानी है।

2. पानी का रासायनिक सूत्र क्या है?
A) CO2
B) O2
C) H2O
D) NaCl
उत्तर: C
```

## Format 2 — प्रश्न/विकल्प वाले दस्तावेज़ से

हर प्रश्न में `प्रश्न:`, `विकल्प:`, `उत्तर:` और वैकल्पिक `व्याख्या:` लिखें। प्रश्न से पहले heading भी दे सकते हैं:

```text
सामान्य विज्ञान — महत्वपूर्ण प्रश्न

जल का सूत्र
प्रश्न: पानी का रासायनिक सूत्र क्या है?
विकल्प: A) CO2, B) O2, C) H2O, D) NaCl
उत्तर: C
व्याख्या: पानी में हाइड्रोजन के दो और ऑक्सीजन का एक परमाणु होता है।
```

## Video workflow

- GitHub → Actions → **Text Quiz to Video** → Run workflow से TXT चुनें।
- Actions में Video Title, YouTube Description और Video Duration (Auto/10/20/30/40/50/60 मिनट) भर सकते हैं।
- पहली आवाज़ Kokoro `hm_omega` होगी। जिस segment में Kokoro विफल होगा, केवल उसी segment में Hindi Male `Madhur` fallback होगा। अगले segment पर Kokoro फिर try होगा।
- स्क्रीन पर Hindi और parentheses में English text दोनों रहेंगे; narration में parentheses वाली English translation नहीं पढ़ी जाएगी।
- हर प्रश्न के बाद Countdown 5 सेकंड रहेगा। व्याख्या मौजूद हो तो उत्तर के बाद अलग explanation slide बनेगी।
- YouTube upload हमेशा **Unlisted** होगा। Push से auto-run होने पर upload की कोशिश होगी; Actions में upload को बंद भी कर सकते हैं।
- YouTube secrets उपलब्ध न हों तो वीडियो Actions के Artifacts में मिलेगा।

YouTube JSON secrets: `YT_CLIENT` में पूरा Google OAuth client JSON और `YT_TOKEN` में पूरा credentials/token JSON (जिसमें `refresh_token` हो) रखें। पुराने `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` secrets भी समर्थित हैं।
