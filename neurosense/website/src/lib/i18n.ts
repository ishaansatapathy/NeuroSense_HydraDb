import { createContext, useContext } from 'react'
import { GESTURE_MESSAGES, type Gesture } from '../config/gestures'
import { INDIC_GESTURES, INDIC_LANGUAGES, INDIC_UI, type UiKey } from './indicText'

/** Every language here is also spoken by ElevenLabs Eleven v3 (and by the browser's voices where it has them). */
export const LANGUAGES = [
  { code: 'en', label: 'English', speech: 'en-US' },
  { code: 'hi', label: 'हिन्दी', speech: 'hi-IN' },
  ...INDIC_LANGUAGES,
  { code: 'es', label: 'Español', speech: 'es-ES' },
  { code: 'fr', label: 'Français', speech: 'fr-FR' },
  { code: 'ar', label: 'العربية', speech: 'ar-SA' },
  { code: 'zh', label: '中文', speech: 'zh-CN' },
] as const

export type Lang = (typeof LANGUAGES)[number]['code']

const UI: Record<Lang, Record<UiKey, string>> = {
  ...INDIC_UI,
  en: {
    getReady: 'Get ready…',
    heldPlusOne: 'Great! +1 — pose held ✓',
    holdLonger: 'Close! Hold the pose a bit longer',
    matchPose: 'Match the target pose in frame',
    breathe: "Take a slow breath — we've slowed the pace for you.",
    moodCalm: 'Calm',
    moodStrained: 'Strained',
    moodFrustrated: 'Frustrated',
    mood: 'Mood',
  },
  hi: {
    getReady: 'तैयार हो जाइए…',
    heldPlusOne: 'शाबाश! +1 — पोज़ बना रहा ✓',
    holdLonger: 'लगभग! पोज़ थोड़ा और देर तक रोकिए',
    matchPose: 'फ्रेम में लक्ष्य पोज़ बनाइए',
    breathe: 'धीरे से साँस लीजिए — हमने रफ़्तार कम कर दी है।',
    moodCalm: 'शांत',
    moodStrained: 'तनाव में',
    moodFrustrated: 'परेशान',
    mood: 'मनोदशा',
  },
  es: {
    getReady: 'Prepárate…',
    heldPlusOne: '¡Genial! +1 — postura mantenida ✓',
    holdLonger: '¡Casi! Mantén la postura un poco más',
    matchPose: 'Imita la postura objetivo en el cuadro',
    breathe: 'Respira despacio — hemos bajado el ritmo para ti.',
    moodCalm: 'Tranquilo',
    moodStrained: 'Tenso',
    moodFrustrated: 'Frustrado',
    mood: 'Ánimo',
  },
  fr: {
    getReady: 'Préparez-vous…',
    heldPlusOne: 'Bravo ! +1 — posture tenue ✓',
    holdLonger: 'Presque ! Tenez la posture un peu plus',
    matchPose: 'Reproduisez la posture cible dans le cadre',
    breathe: 'Respirez lentement — nous avons ralenti le rythme.',
    moodCalm: 'Calme',
    moodStrained: 'Tendu',
    moodFrustrated: 'Frustré',
    mood: 'Humeur',
  },
  ar: {
    getReady: 'استعد…',
    heldPlusOne: 'رائع! +1 — تم تثبيت الوضعية ✓',
    holdLonger: 'اقتربت! ثبّت الوضعية لفترة أطول قليلًا',
    matchPose: 'طابق الوضعية المطلوبة داخل الإطار',
    breathe: 'خذ نفسًا بطيئًا — لقد خففنا الإيقاع من أجلك.',
    moodCalm: 'هادئ',
    moodStrained: 'متوتر',
    moodFrustrated: 'محبط',
    mood: 'الحالة',
  },
  zh: {
    getReady: '准备…',
    heldPlusOne: '太棒了！+1 — 姿势保持住了 ✓',
    holdLonger: '差一点！再多保持一会儿',
    matchPose: '在画面中做出目标姿势',
    breathe: '慢慢深呼吸——我们已为你放慢节奏。',
    moodCalm: '平静',
    moodStrained: '紧张',
    moodFrustrated: '沮丧',
    mood: '情绪',
  },
}

const GESTURES: Record<Exclude<Lang, 'en'>, Record<Gesture, string>> = {
  ...INDIC_GESTURES,
  hi: {
    open_hand: 'अपना हाथ पूरा खोलिए!',
    fist: 'कसकर मुट्ठी बनाइए!',
    point: 'तर्जनी उंगली से इशारा कीजिए!',
    thumbs_up: 'अंगूठा ऊपर कीजिए!',
    peace_sign: 'दो उंगलियाँ ऊपर कीजिए!',
    ok_sign: 'अंगूठे और तर्जनी से OK का गोला बनाइए!',
    pinch: 'अंगूठे और तर्जनी को मिलाइए!',
    flat_hand: 'उंगलियाँ साथ रखें, हथेली सीधी!',
    shaka: 'अंगूठा और छोटी उंगली बाहर निकालिए!',
    rock_on: 'तर्जनी और छोटी उंगली ऊपर कीजिए!',
    stop_hand: 'हथेली आगे कीजिए, जैसे रुकने का इशारा!',
    claw: 'उंगलियाँ मोड़कर पंजे का आकार बनाइए!',
    pinch_wide: 'चौड़ी चुटकी — उंगलियों के सिरे पास लाइए!',
    tripod_grasp: 'अंगूठा, तर्जनी और बीच की उंगली मिलाइए!',
    lateral_pinch: 'बगल से चुटकी बनाइए!',
    number_one: 'एक उंगली दिखाइए!',
    number_two: 'दो उंगलियाँ दिखाइए!',
    number_three: 'तीन उंगलियाँ दिखाइए!',
    number_four: 'चार उंगलियाँ दिखाइए!',
    number_five: 'पाँचों उंगलियाँ दिखाइए!',
    relaxed_spread: 'आराम से उंगलियाँ फैलाइए!',
    half_fist: 'हल्की मुट्ठी — ज़्यादा कसकर नहीं!',
    index_only: 'सिर्फ़ तर्जनी सीधी रखिए!',
    thumb_out: 'अंगूठा बगल में बाहर कीजिए!',
    spread_wide: 'उंगलियाँ जितना हो सके फैलाइए!',
    arm_raise: 'हाथ सीधा सिर के ऊपर उठाइए!',
    elbow_flex: 'कोहनी मोड़िए — हाथ कंधे तक लाइए!',
    shoulder_abduct: 'हाथ बगल से ऊपर उठाइए!',
    wrist_circle: 'कलाई को धीरे-धीरे गोल घुमाइए!',
  },
  es: {
    open_hand: '¡Abre la mano por completo!',
    fist: '¡Cierra el puño con fuerza!',
    point: '¡Señala con el dedo índice!',
    thumbs_up: '¡Pulgar arriba!',
    peace_sign: '¡Dos dedos arriba!',
    ok_sign: '¡Haz un círculo con el pulgar y el índice!',
    pinch: '¡Junta el pulgar y el índice!',
    flat_hand: '¡Dedos juntos, palma plana!',
    shaka: '¡Pulgar y meñique hacia fuera!',
    rock_on: '¡Índice y meñique arriba!',
    stop_hand: '¡Palma al frente, como para detener!',
    claw: '¡Forma de garra, dedos doblados!',
    pinch_wide: '¡Pinza amplia, acerca las puntas!',
    tripod_grasp: '¡Trípode: pulgar, índice y medio!',
    lateral_pinch: '¡Pinza lateral!',
    number_one: '¡Muestra un dedo!',
    number_two: '¡Muestra dos dedos!',
    number_three: '¡Muestra tres dedos!',
    number_four: '¡Muestra cuatro dedos!',
    number_five: '¡Muestra los cinco!',
    relaxed_spread: '¡Relaja y separa los dedos suavemente!',
    half_fist: '¡Puño suave, no muy apretado!',
    index_only: '¡Solo el índice recto!',
    thumb_out: '¡Pulgar hacia el lado!',
    spread_wide: '¡Separa los dedos todo lo que puedas!',
    arm_raise: '¡Levanta el brazo recto por encima de la cabeza!',
    elbow_flex: '¡Dobla el codo y lleva la mano al hombro!',
    shoulder_abduct: '¡Levanta el brazo hacia el lado!',
    wrist_circle: '¡Gira la muñeca en círculos lentos!',
  },
  fr: {
    open_hand: 'Ouvrez grand la main !',
    fist: 'Serrez bien le poing !',
    point: "Pointez l'index !",
    thumbs_up: 'Pouce levé !',
    peace_sign: 'Deux doigts levés !',
    ok_sign: "Faites un cercle avec le pouce et l'index !",
    pinch: "Pincez le pouce et l'index !",
    flat_hand: 'Doigts serrés, paume à plat !',
    shaka: 'Pouce et auriculaire écartés !',
    rock_on: 'Index et auriculaire levés !',
    stop_hand: 'Paume en avant, comme pour dire stop !',
    claw: 'Forme de griffe, doigts pliés !',
    pinch_wide: 'Pince large, rapprochez les bouts des doigts !',
    tripod_grasp: 'Trépied : pouce, index et majeur !',
    lateral_pinch: 'Pincez par le côté !',
    number_one: 'Montrez un doigt !',
    number_two: 'Montrez deux doigts !',
    number_three: 'Montrez trois doigts !',
    number_four: 'Montrez quatre doigts !',
    number_five: 'Montrez les cinq doigts !',
    relaxed_spread: 'Détendez et écartez doucement les doigts !',
    half_fist: 'Poing léger, pas trop serré !',
    index_only: "Seulement l'index tendu !",
    thumb_out: 'Pouce sur le côté !',
    spread_wide: 'Écartez les doigts au maximum !',
    arm_raise: 'Levez le bras tendu au-dessus de la tête !',
    elbow_flex: "Pliez le coude, main vers l'épaule !",
    shoulder_abduct: 'Levez le bras sur le côté !',
    wrist_circle: 'Tournez le poignet en cercles lents !',
  },
  ar: {
    open_hand: 'افتح يدك بالكامل!',
    fist: 'اقبض يدك بقوة!',
    point: 'أشر بإصبع السبابة!',
    thumbs_up: 'ارفع الإبهام!',
    peace_sign: 'ارفع إصبعين!',
    ok_sign: 'اصنع دائرة بالإبهام والسبابة!',
    pinch: 'اضغط الإبهام والسبابة معًا!',
    flat_hand: 'ضم الأصابع واجعل الكف مستويًا!',
    shaka: 'أخرج الإبهام والخنصر!',
    rock_on: 'ارفع السبابة والخنصر!',
    stop_hand: 'الكف إلى الأمام مثل إشارة التوقف!',
    claw: 'اصنع شكل المخلب بأصابع مثنية!',
    pinch_wide: 'قرصة واسعة، قرّب أطراف الأصابع!',
    tripod_grasp: 'الإبهام والسبابة والوسطى معًا!',
    lateral_pinch: 'اقرص من الجانب!',
    number_one: 'أظهر إصبعًا واحدًا!',
    number_two: 'أظهر إصبعين!',
    number_three: 'أظهر ثلاثة أصابع!',
    number_four: 'أظهر أربعة أصابع!',
    number_five: 'أظهر الأصابع الخمسة!',
    relaxed_spread: 'استرخِ وافرد أصابعك بلطف!',
    half_fist: 'قبضة خفيفة، ليست مشدودة!',
    index_only: 'السبابة فقط مستقيمة!',
    thumb_out: 'الإبهام إلى الجانب!',
    spread_wide: 'افرد أصابعك قدر ما تستطيع!',
    arm_raise: 'ارفع ذراعك مستقيمة فوق رأسك!',
    elbow_flex: 'اثنِ المرفق وقرّب اليد من الكتف!',
    shoulder_abduct: 'ارفع ذراعك إلى الجانب!',
    wrist_circle: 'أدر معصمك في دوائر بطيئة!',
  },
  zh: {
    open_hand: '把手完全张开！',
    fist: '用力握拳！',
    point: '伸出食指指向前方！',
    thumbs_up: '竖起大拇指！',
    peace_sign: '伸出两根手指！',
    ok_sign: '拇指和食指围成一个圈！',
    pinch: '拇指和食指捏在一起！',
    flat_hand: '手指并拢，手掌放平！',
    shaka: '伸出拇指和小指！',
    rock_on: '竖起食指和小指！',
    stop_hand: '手掌向前，做"停"的手势！',
    claw: '手指弯曲成爪形！',
    pinch_wide: '大幅捏合，指尖靠近！',
    tripod_grasp: '拇指、食指、中指三指捏合！',
    lateral_pinch: '从侧面捏合！',
    number_one: '伸出一根手指！',
    number_two: '伸出两根手指！',
    number_three: '伸出三根手指！',
    number_four: '伸出四根手指！',
    number_five: '五指全部伸出！',
    relaxed_spread: '放松，轻轻张开手指！',
    half_fist: '轻轻握拳，不要太紧！',
    index_only: '只伸直食指！',
    thumb_out: '拇指向外伸！',
    spread_wide: '尽量张开手指！',
    arm_raise: '手臂伸直举过头顶！',
    elbow_flex: '弯曲手肘，手碰肩膀！',
    shoulder_abduct: '手臂向侧面抬起！',
    wrist_circle: '慢慢转动手腕画圈！',
  },
}

export const STORAGE_KEY = 'nh_lang'

export function readStoredLang(): Lang {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v && LANGUAGES.some((l) => l.code === v)) return v as Lang
  } catch {
    /* storage blocked */
  }
  return 'en'
}

export interface I18nValue {
  lang: Lang
  setLang: (l: Lang) => void
  t: (key: UiKey) => string
  gestureMsg: (g: Gesture) => string
  speechLang: string
}

export const I18nContext = createContext<I18nValue | null>(null)

export function buildI18nValue(lang: Lang, setLang: (l: Lang) => void): I18nValue {
  return {
    lang,
    setLang,
    t: (key) => UI[lang][key],
    gestureMsg: (g) => (lang === 'en' ? GESTURE_MESSAGES[g] : GESTURES[lang][g]),
    speechLang: LANGUAGES.find((l) => l.code === lang)?.speech ?? 'en-US',
  }
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useI18n must be used inside I18nProvider')
  return ctx
}
