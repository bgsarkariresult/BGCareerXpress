# साप्ताहिक मैराथन वीडियो + Offline practice website

**क्यों:** done/ के बन चुके प्रश्न दोबारा काम आएँ, बिना Gemini के।

**तरीके:** (1) auto-quiz.yml में ही मैराथन जोड़ना — रोज़ वाले वीडियो बिगड़ने का खतरा। (2) अलग marathon.yml जो वही scripts चलाए — कुछ YAML दोहराता है, पर अलग-थलग है। **चुना: 2।**

**मैराथन:** रविवार रात 2 बजे (IST) पिछले 7 दिन के 100 प्रश्न, 11:00 बजे public; Telegram पर 100 पोल नहीं।

**Website:** practice/ में PWA (service worker), data.json deploy के समय done/ से बनता है; एक बार खुलने के बाद offline।
