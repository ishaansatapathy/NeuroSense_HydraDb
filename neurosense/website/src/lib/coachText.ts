/** What the twin's coach says, in every UI language. Finger names fill the {finger} slot. */
import type { Lang } from './i18n'
import type { CoachSay } from './twinCoach'
import type { Finger } from './handModel'
import { INDIC_COACH, INDIC_FINGERS } from './indicText'

type Key = CoachSay['key']

const TEXT: Record<Lang, Record<Key, string>> = {
  ...INDIC_COACH,
  en: {
    showHand: 'Bring your hand into the camera view',
    moveSlowly: 'Start with a small movement — move your fingers slowly',
    bendMore: 'Bend your {finger} a little more',
    openMore: 'Straighten your {finger} a little more',
    focusOn: 'This one again — focus on your {finger}',
    easierPose: "Let's try an easier version of this pose",
    assistOn: 'Partial movement counts now — every bit of bend helps',
    slower: 'More time for each pose now — no rush',
    levelUp: "You've got it — back to the full pose",
  },
  hi: {
    showHand: 'अपना हाथ कैमरे के सामने लाइए',
    moveSlowly: 'छोटी हरकत से शुरू कीजिए — उँगलियाँ धीरे-धीरे हिलाइए',
    // finger first, so "अँगूठा" (masculine) and "तर्जनी" (feminine) both read correctly
    bendMore: '{finger} — थोड़ा और मोड़िए',
    openMore: '{finger} — थोड़ा और सीधा कीजिए',
    focusOn: 'यह पोज़ फिर से — अपनी {finger} पर ध्यान दीजिए',
    easierPose: 'चलिए इस पोज़ का आसान रूप करते हैं',
    assistOn: 'अब थोड़ी हरकत भी गिनी जाएगी — हर मोड़ मायने रखता है',
    slower: 'अब हर पोज़ के लिए ज़्यादा समय है — कोई जल्दी नहीं',
    levelUp: 'शाबाश — अब पूरा पोज़ फिर से',
  },
  es: {
    showHand: 'Pon la mano frente a la cámara',
    moveSlowly: 'Empieza con un movimiento pequeño — mueve los dedos despacio',
    bendMore: 'Dobla un poco más el {finger}',
    openMore: 'Estira un poco más el {finger}',
    focusOn: 'Otra vez esta — concéntrate en el {finger}',
    easierPose: 'Probemos una versión más fácil de esta postura',
    assistOn: 'Ahora cuenta el movimiento parcial — cada poco ayuda',
    slower: 'Ahora tienes más tiempo para cada postura — sin prisa',
    levelUp: '¡Lo tienes! Volvemos a la postura completa',
  },
  fr: {
    showHand: 'Placez votre main devant la caméra',
    moveSlowly: 'Commencez par un petit mouvement — bougez lentement les doigts',
    bendMore: 'Pliez un peu plus votre {finger}',
    openMore: 'Tendez un peu plus votre {finger}',
    focusOn: 'Encore celle-ci — concentrez-vous sur votre {finger}',
    easierPose: 'Essayons une version plus facile de cette posture',
    assistOn: 'Le mouvement partiel compte maintenant — chaque flexion aide',
    slower: 'Plus de temps pour chaque posture — sans vous presser',
    levelUp: 'Bravo — retour à la posture complète',
  },
  ar: {
    showHand: 'ضع يدك أمام الكاميرا',
    moveSlowly: 'ابدأ بحركة صغيرة — حرّك أصابعك ببطء',
    bendMore: 'اثنِ {finger} قليلًا أكثر',
    openMore: 'افرد {finger} قليلًا أكثر',
    focusOn: 'هذه الوضعية مجددًا — ركّز على {finger}',
    easierPose: 'لنجرّب نسخة أسهل من هذه الوضعية',
    assistOn: 'الحركة الجزئية تُحتسب الآن — كل انثناء يساعد',
    slower: 'وقت أطول لكل وضعية الآن — لا داعي للعجلة',
    levelUp: 'أحسنت — نعود إلى الوضعية الكاملة',
  },
  zh: {
    showHand: '请把手放到摄像头前',
    moveSlowly: '先从小动作开始——慢慢活动手指',
    bendMore: '把{finger}再弯曲一点',
    openMore: '把{finger}再伸直一点',
    focusOn: '再做一次这个姿势——注意你的{finger}',
    easierPose: '我们试试这个姿势的简单版本',
    assistOn: '现在部分动作也算数——每一点弯曲都有帮助',
    slower: '现在每个姿势有更多时间——不着急',
    levelUp: '做到了——回到完整姿势',
  },
}

const FINGER_NAMES: Record<Lang, Record<Finger, string>> = {
  ...INDIC_FINGERS,
  en: { thumb: 'thumb', index: 'index finger', middle: 'middle finger', ring: 'ring finger', pinky: 'little finger' },
  hi: { thumb: 'अँगूठा', index: 'तर्जनी', middle: 'बीच की उँगली', ring: 'अनामिका', pinky: 'छोटी उँगली' },
  es: { thumb: 'pulgar', index: 'índice', middle: 'dedo medio', ring: 'anular', pinky: 'meñique' },
  fr: { thumb: 'pouce', index: 'index', middle: 'majeur', ring: 'annulaire', pinky: 'auriculaire' },
  ar: { thumb: 'الإبهام', index: 'السبابة', middle: 'الإصبع الوسطى', ring: 'البنصر', pinky: 'الخنصر' },
  zh: { thumb: '拇指', index: '食指', middle: '中指', ring: '无名指', pinky: '小指' },
}

export function coachText(lang: Lang, say: CoachSay): string {
  const template = TEXT[lang]?.[say.key] ?? TEXT.en[say.key]
  return 'finger' in say ? template.replace('{finger}', FINGER_NAMES[lang]?.[say.finger] ?? FINGER_NAMES.en[say.finger]) : template
}

export function fingerName(lang: Lang, finger: Finger): string {
  return FINGER_NAMES[lang]?.[finger] ?? FINGER_NAMES.en[finger]
}
