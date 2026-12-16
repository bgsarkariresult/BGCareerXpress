# PDF से क्विज़ कतार — Implementation Plan

**Spec:** docs/superpowers/specs/2026-12-16-pdf-to-queue-design.md
**Execution:** inline, इसी session में (user ने कहा: code लिखकर repo में push करें)।

1. `scripts/ocr_mcq.py` — OCR text -> सवाल (pure functions), शक की वजह, queue format।
   Tests: `tests/test_ocr_mcq.py`। हर लिखा सवाल `parse_quiz.parse` से वैसा ही वापस पढ़ा जाए।
2. `scripts/pdf_to_queue.py` — download, pdftoppm, tesseract, Gemini (page cache, limit पर रुकना), queue/ और review/।
3. `.github/workflows/pdf-questions.yml` — inputs, cache से resume, commit; README और config।
4. जाँच: unit tests; नमूना PDF के कुछ page पर असली OCR; Gemini नकली जवाब से।

## Review Focus
- गलत पढ़ा गया `Ans.` अक्षर → सवाल कतार में बिना जाँच न जाए।
- AI का उत्तर OCR के साफ़ उत्तर से अलग → review/ में।
- Gemini limit/error → अधूरी कतार न लिखी जाए, अगली run वहीं से।
- Drive link log में न दिखे।
- व्याख्या में `(a)` या `2.` हो → queue file का parse न बिगड़े।
