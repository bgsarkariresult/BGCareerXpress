/**
 * apsdv.js — Offline Legacy APS-DV-Priyanka (DV-TT / ISFOC style) to Unicode Devanagari Converter
 *
 * Works in both browsers (attaches window.convertApsDv / window.ApsDvConverter)
 * and Node.js (exports convertApsDv, MAPS, isApsDvFontName via module.exports).
 * Zero dependencies, no build step.
 *
 * Verification Legend in Mapping Tables:
 *   [VERIFIED]  = Directly confirmed against the 6 ground-truth PDF samples.
 *   [INFERRED]  = Derived from the DV-TT / DV-TTYogesh / ISFOC layout family;
 *                 PLEASE verify against the real embedded APS-DV-Priyanka TTF glyph sheet.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    var api = factory();
    root.convertApsDv = api.convertApsDv;
    root.ApsDvConverter = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  // Internal Private-Use-Area markers used during matra/reph reordering
  var MARK_SHORT_I = '\uE001'; // legacy 'ef' (ि), moved after consonant cluster
  var MARK_REPH = '\uE002';    // legacy '&'  (र्), moved before consonant cluster

  /**
   * Multi-character rules applied in descending key length order.
   * Ordered into logical sections for readability and auditing.
   */
  var MULTI_CHAR_RULES = [
    // ── Split-glyph consonants with matra tucked between left stem and right curve ('â') ──
    ['kesâ', '\u0915\u0947'],   // के  [VERIFIED: kesâ -> के]
    ['kewâ', '\u0915\u0948'],   // कै  [INFERRED]
    ['keWâ', '\u0915\u0947\u0902'], // कें [VERIFIED: keWâõerÙe -> केंद्रीय]
    ['keQâ', '\u0915\u0948\u0902'], // कैं [VERIFIED: keQâ[er -> कैंडी]
    ['kegâ', '\u0915\u0941'],   // कु  [VERIFIED: kegâC[«eece -> कुण्डग्राम, kegâue -> कुल]
    ['ketâ', '\u0915\u0942'],   // कू  [INFERRED]
    ['ke=â', '\u0915\u0943'],   // कृ  [VERIFIED: mebmke=âle -> संस्कृत, Deeke=âefleÙee@b -> आकृतियाँ]
    ['keâes', '\u0915\u094B'],  // को  [VERIFIED: keâes -> को]
    ['keâew', '\u0915\u094C'],  // कौ  [VERIFIED: keâewve -> कौन]
    ['keâer', '\u0915\u0940'],  // की  [VERIFIED: keâer -> की]
    ['keâe', '\u0915\u093E'],   // का  [VERIFIED: keâeue -> काल, Yeerceyesškeâe -> भीमबेटका]
    ['keâW', '\u0915\u0947\u0902'], // कें [INFERRED]
    ['keâB', '\u0915\u0901'],   // कँ  [INFERRED]
    ['keâ', '\u0915'],          // क   [VERIFIED: keâye -> कब]
    ['keä', '\u0915\u094D'],    // क्  [VERIFIED: keäÙee -> क्या, MeekeäÙe -> शाक्य]
    ['kâ', '\u0915\u094D'],     // क्  [INFERRED]

    ['Hesâ', '\u092B\u0947'],   // फे  [INFERRED]
    ['Hewâ', '\u092B\u0948'],   // फै  [INFERRED]
    ['HeWâ', '\u092B\u0947\u0902'], // फें [INFERRED]
    ['hegâ', '\u092B\u0941'],   // फु  [VERIFIED: hegâleea -> फुर्ती]
    ['Heâes', '\u092B\u094B'],  // फो  [INFERRED]
    ['Heâew', '\u092B\u094C'],  // फौ  [INFERRED]
    ['Heâer', '\u092B\u0940'],  // फी  [INFERRED]
    ['Heâe', '\u092B\u093E'],   // फा  [VERIFIED: iegHeâeDeeW -> गुफाओं, iegHeâeSB -> गुफाएँ]
    ['Heâ', '\u092B'],          // फ   [VERIFIED via Heâe -> फा]

    // ── Independent Vowels (must run before '&' reph and 'e' aa-matra) ──
    ['$e+', '\u090B'],          // ऋ   [VERIFIED: $e+<eYeosJe -> ऋषभदेव, $e+ef<eheòeve -> ऋषिपत्तन]
    ['DeeW', '\u0913\u0902'],   // ओं  [VERIFIED: iegHeâeDeeW -> गुफाओं]
    ['Deew', '\u0914'],         // औ   [VERIFIED: Deewj -> और]
    ['Dees', '\u0913'],         // ओ   [VERIFIED: Deesef[Mee -> ओडिशा]
    ['DeeB', '\u0906\u0901'],   // आँ  [INFERRED]
    ['Dee', '\u0906'],          // आ   [VERIFIED: DeeÙeespeve -> आयोजन, Deevebo -> आनंद]
    ['De', '\u0905'],           // अ   [VERIFIED: Deheefj«en -> अपरिग्रह]
    ['F&', '\u0908'],           // ई   [VERIFIED: ngF& -> हुई, F&Õej -> ईश्वर]
    ['FË', '\u0908\u0902'],     // ईं  [VERIFIED: FË‖eW -> ईंटें]
    ['SB', '\u090F\u0901'],     // एँ  [VERIFIED: iegHeâeSB -> गुफाएँ]
    ['Ss', '\u0910'],           // ऐ   [VERIFIED: Ssmeer -> ऐसी]

    // ── Special Conjuncts with vertical bar 'e' ──
    ['Øe', '\u092A\u094D\u0930'],   // प्र  [VERIFIED: ØeeÛeerve -> प्राचीन, ØeosMe -> प्रदेश]
    ['«e', '\u0917\u094D\u0930'],   // ग्र  [VERIFIED: «eece -> ग्राम, «ebLe -> ग्रंथ, Deheefj«en -> अपरिग्रह]
    ['≈e', '\u0926\u094D\u092F'],   // द्य  [VERIFIED: efJe≈eemeeiej -> विद्यासागर]
    ['\'eâ', '\u092B\u094D\u0930'], // फ्र  [VERIFIED: ¯eâebmeermeer -> फ्रांसीसी (after ¯ -> ')]
    ['Õe', '\u0936\u094D\u0935'],   // श्व  [VERIFIED: F&’ej -> ईश्वर (after ’ -> Õ)]
    ['ße', '\u0936\u094D\u0930'],   // श्र  [VERIFIED: ßeeJemleer -> श्रावस्ती, ßeeruebkeâe -> श्रीलंका]
    ['$e', '\u0924\u094D\u0930'],   // त्र  [VERIFIED: heefJe$e -> पवित्र, ieCelev$e -> गणतंत्र]
    ['#e', '\u0915\u094D\u0937'],   // क्ष  [VERIFIED: efMe#ee -> शिक्षा, #ecee -> क्षमा]
    ['%e', '\u091C\u094D\u091E'],   // ज्ञ  [VERIFIED: %eeve -> ज्ञान]
    ['òeâ', '\u0915\u094D\u0924'],  // क्त  [VERIFIED: cegefòeâ -> मुक्ति, JÙeefòeâ -> व्यक्ति, efJeYeòeâ -> विभक्त]
    ['òe', '\u0924\u094D\u0924'],   // त्त  [VERIFIED: megòe -> सुत्त, efÛeòe -> चित्त]
    ['‗eâ', '\u0915\u094D\u0930'],  // क्र  [VERIFIED: Oece&Ûe‗eâ -> धर्मचक्र, ceneefYeefve<‗eâceCe -> महाभिनिष्क्रमण]
    ['‗e', '\u0935\u094D\u0930'],   // व्र  [VERIFIED: cene‗ele -> महाव्रत]
    ['Ùe', '\u092F'],               // य    [VERIFIED: leeceühee<eeCeerÙe -> ताम्रपाषाणीय, ceOÙe -> मध्य, jeÙemesve -> रायसेन]

    // ── Nukta consonants (multi-char forms must precede bare '[' / '{') ──
    ['Ì[', '\u095C'], // ड़ [VERIFIED: peesÌ[er -> जोड़ी, heneÌ[er -> पहाड़ी, pegÌ[e -> जुड़ा]
    ['Ì{', '\u095D'], // ढ़ [VERIFIED: yeÌ{leer -> बढ़ती]
    ['peâ', '\u095B'], // ज़ [INFERRED]
    ['[e+', '\u095C'], // ड़ alt [INFERRED]
    ['{e+', '\u095D'], // ढ़ alt [INFERRED]

    // ── Full consonants formed by (half-consonant + 'e' vertical bar) ──
    ['Ke', '\u0916'], // ख [VERIFIED: Keespe -> खोज, efvecveefueefKele -> निम्नलिखित]
    ['ie', '\u0917'], // ग [VERIFIED: iegHeâeDeeW -> गुफाओं]
    ['Ie', '\u0918'], // घ [VERIFIED: Ie‖keâ -> घटक, ueIeg -> लघु]
    ['Ûe', '\u091A'], // च [VERIFIED: ØeeÛeerve -> प्राचीन]
    ['pe', '\u091C'], // ज [VERIFIED: Keespe -> खोज, efpeues -> जिले, peevee -> जाना]
    ['Pe', '\u091D'], // झ [VERIFIED: PeejKeb[ -> झारखंड]
    ['Ce', '\u0923'], // ण [VERIFIED: hee<eeCe -> पाषाण, leeceühee<eeCeerÙe -> ताम्रपाषाणीय]
    ['le', '\u0924'], // त [VERIFIED: Fefleneme -> इतिहास, Yeejle -> भारत, efmLele -> स्थित]
    ['Le', '\u0925'], // थ [VERIFIED: Leer -> थी, mLeue -> स्थल, efmLele -> स्थित]
    ['Oe', '\u0927'], // ध [VERIFIED: Oece& -> धर्म, OÙeeve -> ध्यान]
    ['ve', '\u0928'], // न [VERIFIED: ØeeÛeerve -> प्राचीन, keâewve -> कौन, peevee -> जाना]
    ['he', '\u092A'], // प [VERIFIED: hee<eeCe -> पाषाण, ™he -> रूप]
    ['ye', '\u092C'], // ब [VERIFIED: Yeerceyesškeâe -> भीमबेटका, keâye -> कब]
    ['Ye', '\u092D'], // भ [VERIFIED: Yeerceyesškeâe -> भीमबेटका, Yeejle -> भारत, Yeueer -> भली]
    ['ce', '\u092E'], // म [VERIFIED: Yeerce -> भीम, ceW -> में, ceOÙe -> मध्य]
    ['ue', '\u0932'], // ल [VERIFIED: keâeue -> काल, mLeue -> स्थल, efpeues -> जिले]
    ['Je', '\u0935'], // व [VERIFIED: peerJeve -> जीवन, ceneJeerj -> महावीर]
    ['Me', '\u0936'], // श [VERIFIED: ØeosMe -> प्रदेश, JewMeeueer -> वैशाली]
    ['<e', '\u0937'], // ष [VERIFIED: hee<eeCe -> पाषाण, leeceühee<eeCeerÙe -> ताम्रपाषाणीय]
    ['me', '\u0938'], // स [VERIFIED: Fefleneme -> इतिहास, mes -> से, mee -> सा, jeÙemesve -> रायसेन]

    // ── Vowel matras (multi-char forms must precede single-char 'e', 's', 'w') ──
    ['Deef', '\u0905' + MARK_SHORT_I], // अ + ि [VERIFIED: Deefvlece -> अंतिम, Deefnbmee -> अहिंसा, DeefYe«enCe -> अभिग्रहण]
    ['bef', '\u0902' + MARK_SHORT_I], // ं + ि [VERIFIED: cebefoj -> मंदिर, mebefÛele -> संचित]
    ['ef', MARK_SHORT_I],           // ि (reordered later) [VERIFIED: Fefleneme, efvecveefueefKele, efmLele, efpeues]
    ['er', '\u0940'],               // ी  [VERIFIED: keâer -> की, Yeerce -> भीम, Leer -> थी, Yeueer -> भली]
    ['eR', '\u0940\u0902'],         // ीं [VERIFIED: JeeR -> वीं, LeeR -> थीं, veeRJe -> नींव]
    ['es', '\u094B'],               // ो  [VERIFIED: Keespe -> खोज, ØeosMe -> प्रदेश]
    ['ew', '\u094C'],               // ौ  [VERIFIED: keâewve -> कौन]
    ['be', '\u093E\u0901'],         // ाँ [VERIFIED: Yebeefle -> भाँति]
    ['eX', '\u094B\u0902' + MARK_REPH] // ों + reph [VERIFIED: Je<eeX -> वर्षों, keâceeX -> कर्मों, OeceeX -> धर्मों]
  ];


  // ── असली PDF (RRB GK) की जाँच से जोड़े गए नियम ──
  MULTI_CHAR_RULES.push(
    ['heâ', '\u092B'],            // फ  [VERIFIED: heâmeueeW -> फसलों, efJeheâuelee -> विफलता]
    ['eq', MARK_SHORT_I],         // ि (बोल्ड रूप) [VERIFIED: eqmLele -> स्थित]
    ['@b', '\u0901'],             // ँ  [VERIFIED: Deeke=âefleÙee@b -> आकृतियाँ]
    ['x', '\u0947' + MARK_REPH]   // े + र् [VERIFIED: meJex#eCe -> सर्वेक्षण, keâevexefueÙeve -> कार्नेलियन]
  );

  // Sort strictly by legacy key length descending so longest match wins
  MULTI_CHAR_RULES.sort(function (a, b) {
    return b[0].length - a[0].length;
  });

  /**
   * Single-character fallback table.
   * Any character not listed here passes through unchanged (digits, spaces, punctuation, Latin).
   */
  var SINGLE_CHAR_MAP = {

    // ── असली PDF जाँच से जोड़े (नीचे के उदाहरण PDF के शब्द) ──
    'f': MARK_SHORT_I,       // ि (span की शुरुआत में 'e' गुम) [VERIFIED: fmebOeg -> सिंधु]
    'd': '\u094D',           // ् [VERIFIED: meved -> सन्]
    '@': '\u0949',           // ॉ [VERIFIED: pee@ve -> जॉन, }e@[& -> लॉर्ड]
    '|': MARK_REPH,          // र् [VERIFIED: Jee|Cele -> वर्णित]
    'Å': '\u0926\u094D\u092F', // द्य [VERIFIED: ÙeÅeefhe -> यद्यपि]
    '§': '\u0936\u094D\u091A', // श्च [VERIFIED: efveef§ele -> निश्चित]
    '\u00AD': '\u0937\u094D\u091F', // ष्ट [VERIFIED: efJeefMe­ -> विशिष्ट]
    '‰': '\u0937\u094D\u0920', // ष्ठ [VERIFIED: Øeefleef‰le -> प्रतिष्ठित]
    'ò': '\u0924\u094D\u0924\u094D', // त्त् [VERIFIED: leòJeeLe& -> तत्त्वार्थ]
    'ë': '\u0936\u094D',     // श् [VERIFIED: ëe=bieej -> शृंगार]
    'ø': '\u092B\u094D\u0930', // फ्र [VERIFIED: øesâmkeâes -> फ्रेस्को]
    'ù': '\u0939\u0943',     // हृ [VERIFIED: ùoÙe -> हृदय]
    'â': '',                 // बचा हुआ जोड़-चिह्न हटाओ (क/फ के पूरे रूप में पहले ही शामिल)

    // ── Independent Vowels ──
    'F': '\u0907',  // इ  [VERIFIED: Fefleneme -> इतिहास]
    'G': '\u0909',  // उ  [INFERRED]
    'T': '\u090A',  // ऊ  [INFERRED]
    'S': '\u090F',  // ए  [VERIFIED: iegHeâeSB -> गुफाएँ]

    // ── Full Consonants (do not take trailing 'e' to complete) ──
    'j': '\u0930',  // र  [VERIFIED: Yeejle -> भारत, jeÙemesve -> रायसेन]
    'o': '\u0926',  // द  [VERIFIED: ØeosMe -> प्रदेश]
    'n': '\u0939',  // ह  [VERIFIED: Fefleneme -> इतिहास, ngF& -> हुई, nw -> है]
    'š': '\u091F',  // ट  [VERIFIED: Yeerceyesškeâe -> भीमबेटका]
    '‖': '\u091F',  // ट alt [VERIFIED: efvekeâ‖ -> निकट, hee‖efueheg$e -> पाटलिपुत्र, keâ‖keâ -> कटक]
    '™': '\u0930\u0942', // रू [VERIFIED: ™he -> रूप]
    '¤': '\u0930\u0942', // रू alt [VERIFIED: ¤he -> रूप]
    '®': '\u0930\u0941', // रु [VERIFIED: G®Jesuee -> उरुवेला, ieg® -> गुरु]
    'ª': '\u0930\u0941', // रु alt [INFERRED]
    '›': '\u0915\u094D\u0930', // क्र [INFERRED]
    '¶': '\u0917\u094D\u0930', // ग्र [INFERRED]
    '«': '\u0917\u094D\u0930', // ग्र [VERIFIED: Deheefj«en -> अपरिग्रह, kegâC[«eece -> कुण्डग्राम, «ebLe -> ग्रंथ]
    'É': '\u0926\u094D\u0935', // द्व [VERIFIED: Éeje -> द्वारा, efÉleerÙe -> द्वितीय, efJeÉeve -> विद्वान]
    'æ': '\u0926\u094D\u0927', // द्ध [VERIFIED: efmeæ -> सिद्ध, yeewæ -> बौद्ध, yegæ -> बुद्ध, Megæ -> शुद्ध]
    'ö': '\u0926\u094D\u0926', // द्द [VERIFIED: Kegökeâ -> खुद्दक, GösMÙe -> उद्देश्य]
    'õ': '\u0926\u094D\u0930', // द्र [VERIFIED: mLetueYeõ -> स्थूलभद्र, Yeõyeeng -> भद्रबाहु, Ûevõieghle -> चंद्रगुप्त]
    'Õ': '\u0936\u094D\u0935', // श्व [VERIFIED: Õesleebyej -> श्वेतांबर, F&Õej -> ईश्वर]
    '°': '\u0937\u094D\u091F', // ष्ट [VERIFIED: Âef° -> दृष्टि, ceneje°^ -> महाराष्ट्र]
    'ó': '\u091F\u094D\u091F', // ट्ट [VERIFIED: ÛeóeveeW -> चट्टानों, efceóer -> मिट्टी, keâójlee -> कट्टरता]
    'ú': '\u091F\u094D\u0920', // ट्ठ [VERIFIED: heúeve -> पट्ठान]
    '»': '\u091C\u094D\u0930', // ज्र [VERIFIED: Je»eÙeeve -> वज्रयान]
    'Ö': '\u0928\u094D\u0939', // न्ह [VERIFIED: mce=efleefÛeÖ -> स्मृतिचिन्ह]
    'Œ': '\u0938\u094D\u0924\u094D\u0930', // स्त्र [VERIFIED: JeŒ -> वस्त्र]
    '£': '\u0939\u094D\u0935', // ह्व [VERIFIED: £svemeebie -> ह्वेनसांग]
    '≈': '\u0926\u094D\u092F\u094D', // द्य् [VERIFIED: efJe≈eemeeiej -> विद्यासागर]
    'å': '\u0939\u094D\u092E', // ह्म [VERIFIED: yeÇåceÛeÙe& -> ब्रह्मचर्य]

    // ── Additional Consonants ──
    'Ú': '\u091B',  // छ  [VERIFIED: efueÛÚJeer -> लिच्छवी, Ú"JeeR -> छठवीं]
    '"': '\u0920',  // ठ  [VERIFIED: keâ"esj -> कठोर, ce" -> मठ]
    'þ': '\u0920',  // ठ alt [INFERRED]
    '[': '\u0921',  // ड  [VERIFIED: kegâC[«eece -> कुण्डग्राम, Deesef[Mee -> ओडिशा]
    '{': '\u0922',  // ढ  [VERIFIED: {keâves -> ढकने, {biesMJejer -> ढुंगेश्वरी]
    '¬': '\u0915\u094D\u0930', // क्र alt [INFERRED]
    'î': '\u0926\u094D\u092F', // द्य [INFERRED]
    'Æ': '\u0926\u094D\u0935', // द्व alt [INFERRED]
    'Ï': '\u0926\u094D\u0927', // द्ध alt [INFERRED]
    'Ô': '\u0924\u094D\u0924', // त्त [INFERRED]

    // ── Half Consonants (bare letter without trailing 'e') ──
    'k': '\u0915\u094D', // क्  [INFERRED]
    'K': '\u0916\u094D', // ख्  [INFERRED]
    'i': '\u0917\u094D', // ग्  [INFERRED]
    'I': '\u0918\u094D', // घ्  [INFERRED]
    'Û': '\u091A\u094D', // च्  [INFERRED]
    'p': '\u091C\u094D', // ज्  [INFERRED]
    'P': '\u091D\u094D', // झ्  [INFERRED]
    'C': '\u0923\u094D', // ण्  [INFERRED]
    'l': '\u0924\u094D', // त्  [INFERRED]
    'L': '\u0925\u094D', // थ्  [INFERRED]
    'O': '\u0927\u094D', // ध्  [VERIFIED: ceOÙe -> मध्य]
    'v': '\u0928\u094D', // न्  [INFERRED]
    'h': '\u092A\u094D', // प्  [INFERRED]
    'H': '\u092B\u094D', // फ्  [INFERRED]
    'y': '\u092C\u094D', // ब्  [INFERRED]
    'Y': '\u092D\u094D', // भ्  [INFERRED]
    'c': '\u092E\u094D', // म्  [VERIFIED: efvecveefueefKele -> निम्नलिखित]
    'Ù': '\u092F\u094D', // य्  [INFERRED]
    'u': '\u0932\u094D', // ल्  [INFERRED]
    'J': '\u0935\u094D', // व्  [INFERRED]
    'M': '\u0936\u094D', // श्  [INFERRED]
    '<': '\u0937\u094D', // ष्  [INFERRED]
    'm': '\u0938\u094D', // स्  [VERIFIED: mLeue -> स्थल, efmLele -> स्थित]
    'Ø': '\u092A\u094D\u0930\u094D', // प्र् [INFERRED]
    'ß': '\u0936\u094D\u0930\u094D', // श्र् [INFERRED]
    '$': '\u0924\u094D\u0930\u094D', // त्र् [INFERRED]
    '#': '\u0915\u094D\u0937\u094D', // क्ष् [INFERRED]
    '%': '\u091C\u094D\u091E\u094D', // ज्ञ् [INFERRED]

    // ── Vowel Signs (Matras), Signs & Diacritics ──
    'e': '\u093E',           // ा  [VERIFIED: hee<eeCe -> पाषाण, keâeue -> काल, Yeejle -> भारत]
    'g': '\u0941',           // ु  [VERIFIED: iegHeâeDeeW -> गुफाओं, ngF& -> हुई]
    't': '\u0942',           // ू  [VERIFIED: mlethe -> स्तूप, mLetue -> स्थूल, cetue -> मूल]
    's': '\u0947',           // े  [VERIFIED: yes -> बे, mes -> से, efpeues -> जिले, ØeosMe -> प्रदेश]
    'w': '\u0948',           // ै  [VERIFIED: nw -> है]
    'W': '\u0947\u0902',     // ें [VERIFIED: ceW -> में]
    'Q': '\u0948\u0902',     // ैं [VERIFIED: nQ -> हैं]
    'b': '\u0902',           // ं  [VERIFIED: heebÛe -> पाँच, yebOeve -> बंधन, mebmke=âle -> संस्कृत]
    'B': '\u0901',           // ँ  [VERIFIED: iegHeâeSB -> गुफाएँ, heeBÛe -> पाँच, keâneB -> कहाँ]
    '=': '\u0943',           // ृ  [VERIFIED: ie=n -> गृह, le=<Cee -> तृष्णा, Je=<eYe -> वृषभ, ce=lÙeg -> मृत्यु]
    'Â': '\u0926\u0943',     // दृ [VERIFIED: Âef° -> दृष्टि]
    'ü': '\u094D\u0930',     // ्र (rakar) [VERIFIED: leeceühee<eeCeerÙe -> ताम्रपाषाणीय]
    'Ç': '\u094D\u0930',     // ्र (rakar alt) [VERIFIED: yeÇÿeÛeÙe& -> ब्रह्मचर्य, yeÇeÿeCeeW -> ब्राह्मणों]
    '^': '\u094D\u0930',     // ्र (bottom rakar for ट/ष्ट) [VERIFIED: ceneje°^ -> महाराष्ट्र, peesjesDeeefmš^Ùeve -> जोरोआस्ट्रियन]
    '&': MARK_REPH,          // र् (reph, reordered later) [VERIFIED: Oece& -> धर्म, leerLe& -> तीर्थ, Je<e& -> वर्ष]
    'Ë': '\u0902' + MARK_REPH, // ं + reph [VERIFIED: leerLeËkeâj -> तीर्थंकर, efve«eËLe -> निग्रंथ]
    '„': '\u0943',           // ृ alt [INFERRED]
    'à': '\u0902',           // ं alt [INFERRED]
    '~': '\u0964',           // । (danda) [VERIFIED: nw~ -> है।]
    '—': '\u0965',           // ॥ (double danda) [INFERRED]
    ']': '.',                // . (period in YCT APS-DV font) [VERIFIED: F&] het] -> ई. पू.]
    '\\': '\u094D',          // ् (explicit halant / virama) [INFERRED]
    '+': '\u093C'            // ़ (nukta) [INFERRED]
  };

  // Devanagari Unicode helpers for reordering
  var DEV_CONS = '[\u0915-\u0939\u0958-\u095F]';
  var NUKTA = '\u093C?';
  var HALANT = '\u094D';
  var MATRAS_AND_MARKS = '[\u093E-\u094C\u0901-\u0903\u0962\u0963]*';

  var SHORT_I_RE = new RegExp(
    MARK_SHORT_I +
    '((?:' + DEV_CONS + NUKTA + HALANT + ')*' + DEV_CONS + NUKTA + '(?:' + HALANT + '\u0930)?)',
    'g'
  );

  var REPH_RE = new RegExp(
    '((?:' + DEV_CONS + NUKTA + HALANT + ')*' + DEV_CONS + NUKTA + MATRAS_AND_MARKS + ')' +
    MARK_REPH,
    'g'
  );

  /**
   * Returns true if a PDF.js font name belongs to the APS-DV family.
   * Examples: "APS-DV-Priyanka", "APS-DV-Priyanka,Bold", "ABCDEF+APS-DV-Yogita,Bold"
   */
  function isApsDvFontName(fontName) {
    if (!fontName || typeof fontName !== 'string') return false;
    return /APS[-_ ]?DV/i.test(fontName);
  }

  /**
   * Normalize pdf.js WinAnsi / subset-encoding variants emitted by
   * APS-DV-PriyankaRoman fonts into the canonical legacy characters used below.
   */
  function normalizeLegacyInput(text) {
    return text
      .replace(/\u201A/g, '\u00E2') // ‚ (0x82) -> â  (fixes क्ा‚ा/क्ा‚ी/क्ा‚ो -> का/की/को, फ्ा‚ -> फ)
      .replace(/\u0178/g, '\u00D9') // Ÿ (0x9F) -> Ù  (fixes Ÿा -> य: परियोजना, यह, तैयार, गयी)
      .replace(/\u00FF/g, '\u00D8') // ÿ -> Ø         (fixes ह्मा -> प्र: प्रथम, प्रणाली, प्रकार, प्राप्त)
      .replace(/\u2015/g, '\u00DB') // ― -> Û         (fixes रूा -> च: चर्च, चंद्र, रचना, चित्रकार, चाइल्ड)
      .replace(/\u221E/g, '\u00B0') // ∞ -> °         (fixes अंतर्रा∞्रीŸा -> अंतर्राष्ट्रीय)
      .replace(/\u00CA/g, '\u00E6') // Ê -> æ         (fixes ह्मासिÊ -> प्रसिद्ध)
      .replace(/\u0131/g, '\u00F5') // ı -> õ         (fixes रूांı -> चंद्र)
      .replace(/\u2019/g, '\u00D5') // ’ -> Õ         (fixes ई’ार -> ईश्वर)
      .replace(/\u00AF/g, '\u0027'); // ¯ -> marker handled below
  }

  /**
   * Core converter for a pure APS-DV string (no mixed-line English heuristics).
   */
  function convertCore(text) {
    if (!text) return '';

    text = normalizeLegacyInput(text);

    var out = '';
    var i = 0;
    var len = text.length;

    while (i < len) {
      var matched = false;
      for (var r = 0; r < MULTI_CHAR_RULES.length; r++) {
        var rule = MULTI_CHAR_RULES[r];
        var key = rule[0];
        if (text.startsWith(key, i)) {
          out += rule[1];
          i += key.length;
          matched = true;
          break;
        }
      }
      if (!matched) {
        var ch = text.charAt(i);
        out += Object.prototype.hasOwnProperty.call(SINGLE_CHAR_MAP, ch)
          ? SINGLE_CHAR_MAP[ch]
          : ch;
        i += 1;
      }
    }

    // Step 2: Reorder short-i marker (ef -> ि) to follow full consonant cluster (+ rakar)
    out = out.replace(SHORT_I_RE, '$1\u093F');
    // Clean up any stray unmatched short-i markers
    out = out.split(MARK_SHORT_I).join('\u093F');

    // Step 3: Reorder reph marker (& -> र्) to precede its consonant cluster
    out = out.replace(REPH_RE, '\u0930\u094D$1');
    // Clean up any stray unmatched reph markers
    out = out.split(MARK_REPH).join('\u0930\u094D');

    out = out.split('\u093E\u0949').join('\u0949');
    out = out.replace(/\u093E\u0949/g, '\u0949');

    // Step 4: Normalize combined vowel matras
    out = out
      .replace(/\u093E\u0947\u0902/g, '\u094B\u0902') // ा + े + ं -> ों
      .replace(/\u093E\u0947/g, '\u094B')             // ा + े -> ो
      .replace(/\u093E\u0948/g, '\u094C')             // ा + ै -> ौ
      .replace(/\u0905\u093E/g, '\u0906')             // अ + ा -> आ
      .replace(/\u0906\u0947\u0902/g, '\u0913\u0902') // आ + े + ं -> ओं
      .replace(/\u0906\u0947/g, '\u0913')             // आ + े -> ओ
      .replace(/\u0906\u0948/g, '\u0914');            // आ + ै -> औ

    return out;
  }

  /**
   * Public API: convertApsDv(text, options)
   *
   * @param {string} text
   * @param {object} [options]
   * @param {boolean} [options.forceApsDv=false]
   *   Set true when calling on text spans known from PDF font metadata to be APS-DV
   *   (disables mixed-line English/parenthesis preservation heuristics).
   * @returns {string} Unicode Devanagari text.
   */
  function convertApsDv(text, options) {
    if (text == null || text === '') return '';
    var opts = options || {};
    if (opts.forceApsDv) {
      return convertCore(String(text));
    }

    // Default mixed-line mode: preserve obvious English/exam metadata substrings
    // such as "Ans. (b) : ", "(a)", "(History)", "(Ancient History)", "(Stone age)".
    var preserveRe = /Ans\.\s*\([a-dA-D]\)\s*:?|\([a-dA-D]\)|\([A-Z][A-Za-z0-9\s.,'/\-]*\)/g;
    var input = String(text);
    var result = '';
    var lastIndex = 0;
    var match;

    while ((match = preserveRe.exec(input)) !== null) {
      if (match.index > lastIndex) {
        result += convertCore(input.slice(lastIndex, match.index));
      }
      result += match[0];
      lastIndex = match.index + match[0].length;
    }
    if (lastIndex < input.length) {
      result += convertCore(input.slice(lastIndex));
    }
    return result;
  }

  return {
    convertApsDv: convertApsDv,
    isApsDvFontName: isApsDvFontName,
    MULTI_CHAR_RULES: MULTI_CHAR_RULES,
    SINGLE_CHAR_MAP: SINGLE_CHAR_MAP
  };
});
