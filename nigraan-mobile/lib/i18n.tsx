/**
 * English and Urdu, from the first screen (FR-M11-10; F3, scene 5).
 *
 * The guards this app serves are often more at home in Urdu, so the language
 * is chosen on the sign-in screen, before anything else is asked of them, and
 * kept on the phone. Urdu lays the screen out right to left: the root view's
 * `direction` flips every row, and text aligns by its own script.
 *
 * Every string the app shows is here, in both languages, so a screen cannot
 * ship half translated: `t` takes only keys that exist in both tables.
 * The Urdu was drafted for review by a native reader before field use.
 */

import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

export type Lang = 'en' | 'ur';

const en = {
  appName: 'Nigraan',
  appRole: 'Field guard',
  'language.en': 'English',
  'language.ur': 'اردو',

  'signIn.title': 'Sign in',
  'signIn.email': 'Email',
  'signIn.password': 'Password',
  'signIn.show': 'Show',
  'signIn.hide': 'Hide',
  'signIn.submit': 'Sign in',
  'signIn.busy': 'Signing in…',
  'signIn.missing': 'Enter your email and password.',
  'signIn.wrong': 'That email and password do not match.',
  'signIn.locked': 'This account is locked. Ask the administrator to unlock it.',
  'signIn.tooMany': 'Too many tries. Wait a few minutes and try again.',
  'signIn.notGuard': 'This app is for field guards. Use the web console.',
  'signIn.unreachable': 'Cannot reach the server at {url}. Check the Wi-Fi and the server address below.',
  'signIn.server': 'Server',
  'signIn.serverChange': 'Change',
  'signIn.serverHint': "The control room laptop's address, for example 10.169.82.192:8080",
  'signIn.serverSave': 'Use this server',
  'signIn.changePassword': 'Choose a new password on the web console first, then sign in here.',
  'signIn.ended': 'Signed out. Sign in again to carry on.',

  'biometric.offer': 'Sign in with your fingerprint next time?',
  'biometric.offerBody': 'Your password stays the way back in if the fingerprint does not work.',
  'biometric.yes': 'Use fingerprint',
  'biometric.no': 'Not now',
  'biometric.prompt': 'Sign in to Nigraan',
  'biometric.unlock': 'Unlock with fingerprint',
  'biometric.failed': 'Not recognised. Try again, or use your password.',

  'lock.title': 'Locked',
  'lock.body': 'Locked after five minutes without use.',
  'lock.launch': 'Locked to keep this phone safe. Unlock to carry on.',
  'lock.password': 'Use password instead',

  'duty.title': 'Duty',
  'duty.OFF_DUTY': 'Off duty',
  'duty.ON_DUTY': 'On duty',
  'duty.ON_SCENE': 'On scene',
  'duty.goOn': 'Go on duty',
  'duty.goOff': 'Go off duty',
  'duty.offNote': 'Off duty: no assignments, and your location is not sent.',
  'duty.onNote': 'On duty: your location goes to the control room every 30 seconds.',
  'duty.sceneNote': 'On scene until you resolve your assignment.',

  'home.assignment': 'Your assignment',
  'home.none': 'Nothing assigned. It appears here, with a sound, the moment it is.',
  'home.recent': 'Earlier today',
  'home.alsoOpen': 'Also assigned to you',
  'home.quiet': 'All quiet',
  'home.open': 'Open',
  'lookout.title': 'Look out for',
  'lookout.note': 'Shared by the control room. Face blurred. A person of interest, not a finding of guilt.',
  'lookout.lastSeen': 'Last seen',
  'lookout.notYet': 'Not seen on another camera yet.',
  'lookout.possible': 'possible match',
  'lookout.person': 'Person',

  'link.live': 'Connected',
  'link.connecting': 'Connecting…',
  'link.offline': 'Not connected. Assignments may arrive late.',

  'status.DISPATCHED': 'Assigned to you',
  'status.ACKNOWLEDGED': 'On the way',
  'status.ON_SCENE': 'On scene',
  'status.RESOLVED': 'Resolved',
  'status.VERIFIED': 'Returned to the control room',
  'status.DISMISSED': 'Called off',
  'status.PENDING_VERIFICATION': 'Being checked',
  'status.DETECTED': 'Detected',

  'class.Fighting': 'Fighting',
  'class.Assault': 'Assault',
  'class.Robbery': 'Robbery',
  'class.Shooting': 'Shooting',
  'class.Intrusion': 'Intrusion',
  'class.UNCLASSIFIED': 'Alert',
  'class.CAMERA_OFFLINE': 'Camera offline',

  'priority.CRITICAL': 'Critical',
  'priority.HIGH': 'High',
  'priority.MEDIUM': 'Medium',
  'priority.LOW': 'Low',

  'source.PANIC': 'Panic button',
  'source.MODEL': 'Camera',
  'source.ZONE_RULE': 'Restricted zone',
  'source.SYSTEM': 'System',

  'incident.where': 'Where',
  'incident.reported': 'Reported',
  'incident.map': 'Map of the place',
  'incident.directions': 'Directions',
  'incident.progress': 'Progress',

  'step.assigned': 'Assigned',
  'step.onTheWay': 'On the way',
  'step.onScene': 'On scene',
  'step.resolved': 'Resolved',
  'incident.gone': 'This assignment is no longer yours.',
  'incident.loading': 'Loading…',

  'action.accept': 'Accept',
  'action.decline': 'Cannot go',
  'action.onScene': 'I am on scene',
  'action.resolve': 'Resolve',
  'action.sending': 'Sending…',

  'decline.title': 'Why can you not go?',
  'decline.ALREADY_ENGAGED': 'Already on another call',
  'decline.TOO_FAR': 'Too far away',
  'decline.OFF_DUTY': 'My shift is ending',
  'decline.NEEDS_BACKUP': 'I need backup first',
  'decline.OTHER': 'Another reason',
  'decline.confirm': 'Return it to the control room',

  'outcome.title': 'What did you find?',
  'outcome.REAL_INCIDENT': 'A real incident',
  'outcome.NOTHING_FOUND': 'Nothing there',
  'outcome.ALREADY_RESOLVED': 'Over before I arrived',
  'outcome.confirm': 'Resolve',

  'common.back': 'Back',
  'common.cancel': 'Cancel',

  'tabs.home': 'Home',
  'tabs.panic': 'Panic',
  'tabs.history': 'History',
  'tabs.settings': 'Settings',

  'history.title': 'History',
  'history.empty': 'Nothing assigned to you yet.',
  'history.all': 'All',
  'history.open': 'Open',
  'history.closed': 'Closed',
  'history.search': 'Search what or where',
  'history.more': 'Show more',

  'settings.title': 'Settings',
  'settings.language': 'Language',
  'settings.biometric': 'Fingerprint sign-in',
  'settings.biometricNone': 'This phone has no fingerprint or face unlock set up.',
  'settings.server': 'Server',
  'settings.serverSave': 'Save',
  'settings.signedInAs': 'Signed in as',
  'settings.account': 'Account',
  'settings.phone': 'This phone',
  'settings.signOut': 'Sign out',
  'settings.push': 'Notifications',
  'push.checking': 'Checking…',
  'push.on': 'On. Assignments reach this phone even when the app is closed.',
  'push.denied': 'Off: this app may not show notifications. Allow them in the phone settings.',
  'push.allow': 'Open phone settings',
  'push.noProject': 'Not set up in this version of the app. Assignments still arrive while the app is open.',
  'push.unavailable':
    'This phone cannot receive notifications. Assignments still arrive while the app is open.',
  'push.failed': 'Could not tell the server where to reach this phone. It tries again at the next sign-in.',

  'assigned.title': 'New assignment',
  'arrival.later': 'Later',

  'gps.denied': 'Location is off. The control room cannot see where you are.',

  'panic.title': 'Panic',
  'panic.press': 'Press to raise the alarm',
  'panic.body': 'You have five seconds to cancel after pressing, so a pocket cannot raise it.',
  'panic.counting': 'Sending in {n}',
  'panic.cancel': 'Cancel',
  'panic.sent': 'Alarm raised. The control room and the nearest guards are told.',
  'panic.failed': 'Not sent. Use the radio.',

  'ago.now': 'just now',
  'ago.min': '{n} min ago',
  'ago.hour': '{n} h ago',
  'ago.yesterday': 'yesterday',
  'ago.day': '{n} days ago',

  'queue.title': 'Not yet sent',
  'queue.waiting': 'Waiting for the connection',
  'queue.sending': 'Sending…',
  'queue.sent': 'Sent',
  'queue.refused': 'Refused',
  'queue.ok': 'OK',
  'queue.note': 'Kept on this phone and sent when the connection returns.',

  'partition.title': "The estate's internet is down.",
  'partition.body': "Assignments still arrive over the estate's own network.",

  'help.title': 'A guard needs help',
  'help.body': '{name} pressed panic.',
  'help.someone': 'A guard',
  'help.ok': 'OK',
} as const;

export type Key = keyof typeof en;

const ur: Record<Key, string> = {
  appName: 'نگران',
  appRole: 'فیلڈ گارڈ',
  'language.en': 'English',
  'language.ur': 'اردو',

  'signIn.title': 'سائن اِن',
  'signIn.email': 'ای میل',
  'signIn.password': 'پاس ورڈ',
  'signIn.show': 'دکھائیں',
  'signIn.hide': 'چھپائیں',
  'signIn.submit': 'سائن اِن کریں',
  'signIn.busy': 'سائن اِن ہو رہا ہے…',
  'signIn.missing': 'اپنا ای میل اور پاس ورڈ لکھیں۔',
  'signIn.wrong': 'یہ ای میل اور پاس ورڈ آپس میں نہیں ملتے۔',
  'signIn.locked': 'یہ اکاؤنٹ بند ہے۔ کھلوانے کے لیے ایڈمنسٹریٹر سے کہیں۔',
  'signIn.tooMany': 'بہت زیادہ کوششیں۔ چند منٹ رک کر دوبارہ کوشش کریں۔',
  'signIn.notGuard': 'یہ ایپ فیلڈ گارڈز کے لیے ہے۔ ویب کنسول استعمال کریں۔',
  'signIn.unreachable': '{url} پر سرور سے رابطہ نہیں ہو رہا۔ وائی فائی اور نیچے سرور کا پتہ چیک کریں۔',
  'signIn.server': 'سرور',
  'signIn.serverChange': 'تبدیل کریں',
  'signIn.serverHint': 'کنٹرول روم لیپ ٹاپ کا پتہ، مثلاً 10.169.82.192:8080',
  'signIn.serverSave': 'یہ سرور استعمال کریں',
  'signIn.changePassword': 'پہلے ویب کنسول پر نیا پاس ورڈ بنائیں، پھر یہاں سائن اِن کریں۔',
  'signIn.ended': 'آپ سائن آؤٹ ہو گئے۔ جاری رکھنے کے لیے دوبارہ سائن اِن کریں۔',

  'biometric.offer': 'اگلی بار فنگر پرنٹ سے سائن اِن کریں؟',
  'biometric.offerBody': 'اگر فنگر پرنٹ کام نہ کرے تو پاس ورڈ سے سائن اِن ہو سکے گا۔',
  'biometric.yes': 'فنگر پرنٹ استعمال کریں',
  'biometric.no': 'ابھی نہیں',
  'biometric.prompt': 'نگران میں سائن اِن کریں',
  'biometric.unlock': 'فنگر پرنٹ سے کھولیں',
  'biometric.failed': 'پہچانا نہیں گیا۔ دوبارہ کوشش کریں یا پاس ورڈ استعمال کریں۔',

  'lock.title': 'لاک',
  'lock.body': 'پانچ منٹ استعمال نہ ہونے پر لاک ہو گئی۔',
  'lock.launch': 'فون کی حفاظت کے لیے لاک ہے۔ جاری رکھنے کے لیے کھولیں۔',
  'lock.password': 'پاس ورڈ سے سائن اِن کریں',

  'duty.title': 'ڈیوٹی',
  'duty.OFF_DUTY': 'ڈیوٹی پر نہیں',
  'duty.ON_DUTY': 'ڈیوٹی پر',
  'duty.ON_SCENE': 'موقع پر',
  'duty.goOn': 'ڈیوٹی شروع کریں',
  'duty.goOff': 'ڈیوٹی ختم کریں',
  'duty.offNote': 'ڈیوٹی پر نہیں: نہ اسائنمنٹ ملے گی، نہ آپ کی لوکیشن جائے گی۔',
  'duty.onNote': 'ڈیوٹی پر: آپ کی لوکیشن ہر 30 سیکنڈ بعد کنٹرول روم جاتی ہے۔',
  'duty.sceneNote': 'اسائنمنٹ حل کرنے تک آپ موقع پر ہیں۔',

  'home.assignment': 'آپ کی اسائنمنٹ',
  'home.none': 'کوئی اسائنمنٹ نہیں۔ جیسے ہی ملے گی، یہاں آواز کے ساتھ آئے گی۔',
  'home.recent': 'آج پہلے',
  'home.alsoOpen': 'آپ کو یہ بھی سونپی گئیں',
  'home.quiet': 'سب پُرسکون ہے',
  'home.open': 'کھولیں',
  'lookout.title': 'نظر رکھیں',
  'lookout.note': 'کنٹرول روم نے بھیجا۔ چہرہ دھندلا ہے۔ یہ مشکوک شخص ہے، مجرم ثابت نہیں۔',
  'lookout.lastSeen': 'آخری بار دیکھا گیا',
  'lookout.notYet': 'ابھی کسی اور کیمرے پر نظر نہیں آیا۔',
  'lookout.possible': 'ممکنہ مماثلت',
  'lookout.person': 'شخص',

  'link.live': 'منسلک',
  'link.connecting': 'رابطہ ہو رہا ہے…',
  'link.offline': 'رابطہ نہیں۔ اسائنمنٹ دیر سے مل سکتی ہے۔',

  'status.DISPATCHED': 'آپ کو سونپی گئی',
  'status.ACKNOWLEDGED': 'راستے میں',
  'status.ON_SCENE': 'موقع پر',
  'status.RESOLVED': 'حل ہو گئی',
  'status.VERIFIED': 'کنٹرول روم کو واپس',
  'status.DISMISSED': 'منسوخ',
  'status.PENDING_VERIFICATION': 'جانچ ہو رہی ہے',
  'status.DETECTED': 'نشاندہی ہوئی',

  'class.Fighting': 'لڑائی',
  'class.Assault': 'حملہ',
  'class.Robbery': 'ڈکیتی',
  'class.Shooting': 'فائرنگ',
  'class.Intrusion': 'بلا اجازت داخلہ',
  'class.UNCLASSIFIED': 'الرٹ',
  'class.CAMERA_OFFLINE': 'کیمرہ بند',

  'priority.CRITICAL': 'انتہائی اہم',
  'priority.HIGH': 'اہم',
  'priority.MEDIUM': 'درمیانہ',
  'priority.LOW': 'کم',

  'source.PANIC': 'پینک بٹن',
  'source.MODEL': 'کیمرہ',
  'source.ZONE_RULE': 'ممنوعہ علاقہ',
  'source.SYSTEM': 'سسٹم',

  'incident.where': 'کہاں',
  'incident.reported': 'اطلاع کا وقت',
  'incident.map': 'جگہ کا نقشہ',
  'incident.directions': 'راستہ',
  'incident.progress': 'پیش رفت',

  'step.assigned': 'سونپی گئی',
  'step.onTheWay': 'راستے میں',
  'step.onScene': 'موقع پر',
  'step.resolved': 'حل ہو گئی',
  'incident.gone': 'یہ اسائنمنٹ اب آپ کی نہیں۔',
  'incident.loading': 'لوڈ ہو رہا ہے…',

  'action.accept': 'قبول کریں',
  'action.decline': 'نہیں جا سکتا',
  'action.onScene': 'میں موقع پر ہوں',
  'action.resolve': 'حل کریں',
  'action.sending': 'بھیجا جا رہا ہے…',

  'decline.title': 'آپ کیوں نہیں جا سکتے؟',
  'decline.ALREADY_ENGAGED': 'پہلے ہی کسی اور کال پر ہوں',
  'decline.TOO_FAR': 'بہت دور ہوں',
  'decline.OFF_DUTY': 'میری شفٹ ختم ہو رہی ہے',
  'decline.NEEDS_BACKUP': 'پہلے مدد چاہیے',
  'decline.OTHER': 'کوئی اور وجہ',
  'decline.confirm': 'کنٹرول روم کو واپس کریں',

  'outcome.title': 'آپ کو کیا ملا؟',
  'outcome.REAL_INCIDENT': 'اصل واقعہ',
  'outcome.NOTHING_FOUND': 'وہاں کچھ نہیں تھا',
  'outcome.ALREADY_RESOLVED': 'میرے پہنچنے سے پہلے ختم ہو چکا تھا',
  'outcome.confirm': 'حل کریں',

  'common.back': 'واپس',
  'common.cancel': 'منسوخ کریں',

  'tabs.home': 'ہوم',
  'tabs.panic': 'پینک',
  'tabs.history': 'ریکارڈ',
  'tabs.settings': 'سیٹنگز',

  'history.title': 'ریکارڈ',
  'history.empty': 'ابھی تک آپ کو کچھ نہیں سونپا گیا۔',
  'history.all': 'سب',
  'history.open': 'کھلی',
  'history.closed': 'بند',
  'history.search': 'کیا یا کہاں تلاش کریں',
  'history.more': 'مزید دکھائیں',

  'settings.title': 'سیٹنگز',
  'settings.language': 'زبان',
  'settings.biometric': 'فنگر پرنٹ سے سائن اِن',
  'settings.biometricNone': 'اس فون پر فنگر پرنٹ یا چہرے سے کھولنا سیٹ نہیں۔',
  'settings.server': 'سرور',
  'settings.serverSave': 'محفوظ کریں',
  'settings.signedInAs': 'سائن اِن',
  'settings.account': 'اکاؤنٹ',
  'settings.phone': 'یہ فون',
  'settings.signOut': 'سائن آؤٹ',
  'settings.push': 'نوٹیفکیشنز',
  'push.checking': 'چیک ہو رہا ہے…',
  'push.on': 'آن۔ ایپ بند ہو تب بھی اسائنمنٹ اس فون پر آئے گی۔',
  'push.denied': 'بند: یہ ایپ نوٹیفکیشن نہیں دکھا سکتی۔ فون کی سیٹنگز میں اجازت دیں۔',
  'push.allow': 'فون کی سیٹنگز کھولیں',
  'push.noProject': 'ایپ کے اس ورژن میں سیٹ نہیں۔ ایپ کھلی ہو تو اسائنمنٹ پھر بھی آئے گی۔',
  'push.unavailable': 'یہ فون نوٹیفکیشن وصول نہیں کر سکتا۔ ایپ کھلی ہو تو اسائنمنٹ پھر بھی آئے گی۔',
  'push.failed': 'سرور کو اس فون کا پتا نہیں بتایا جا سکا۔ اگلے سائن اِن پر دوبارہ کوشش ہو گی۔',

  'assigned.title': 'نئی اسائنمنٹ',
  'arrival.later': 'بعد میں',

  'gps.denied': 'لوکیشن بند ہے۔ کنٹرول روم آپ کی جگہ نہیں دیکھ سکتا۔',

  'panic.title': 'پینک',
  'panic.press': 'الارم کے لیے دبائیں',
  'panic.body': 'دبانے کے بعد پانچ سیکنڈ میں منسوخ کر سکتے ہیں، تاکہ جیب میں غلطی سے نہ دب جائے۔',
  'panic.counting': '{n} سیکنڈ میں بھیجا جائے گا',
  'panic.cancel': 'منسوخ کریں',
  'panic.sent': 'الارم بھیج دیا گیا۔ کنٹرول روم اور قریبی گارڈز کو اطلاع ہو گئی۔',
  'panic.failed': 'نہیں بھیجا جا سکا۔ ریڈیو استعمال کریں۔',

  'ago.now': 'ابھی',
  'ago.min': '{n} منٹ پہلے',
  'ago.hour': '{n} گھنٹے پہلے',
  'ago.yesterday': 'کل',
  'ago.day': '{n} دن پہلے',

  'queue.title': 'ابھی نہیں بھیجا گیا',
  'queue.waiting': 'رابطے کا انتظار',
  'queue.sending': 'بھیجا جا رہا ہے…',
  'queue.sent': 'بھیج دیا گیا',
  'queue.refused': 'رد کر دیا گیا',
  'queue.ok': 'ٹھیک ہے',
  'queue.note': 'اس فون پر محفوظ ہے اور رابطہ بحال ہوتے ہی بھیج دیا جائے گا۔',

  'partition.title': 'اسٹیٹ کا انٹرنیٹ بند ہے۔',
  'partition.body': 'اسائنمنٹ پھر بھی اسٹیٹ کے اپنے نیٹ ورک پر آتی ہیں۔',

  'help.title': 'ایک گارڈ کو مدد چاہیے',
  'help.body': '{name} نے پینک بٹن دبایا۔',
  'help.someone': 'ایک گارڈ',
  'help.ok': 'ٹھیک ہے',
};

const TABLES: Record<Lang, Record<Key, string>> = { en, ur };
const LANG_KEY = 'nigraan.language';

interface I18n {
  lang: Lang;
  rtl: boolean;
  setLang: (lang: Lang) => void;
  t: (key: Key, vars?: Record<string, string | number>) => string;
  /** A key built at run time, such as `status.${s}`, with a fallback when the server sends something new. */
  tx: (key: string, fallback: string) => string;
}

const Context = createContext<I18n | null>(null);

function format(text: string, vars?: Record<string, string | number>): string {
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(vars[name] ?? ''));
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>('en');

  useEffect(() => {
    AsyncStorage.getItem(LANG_KEY)
      .then((stored) => {
        if (stored === 'en' || stored === 'ur') setLangState(stored);
      })
      .catch(() => undefined);
  }, []);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    AsyncStorage.setItem(LANG_KEY, next).catch(() => undefined);
  }, []);

  const value = useMemo<I18n>(() => {
    const table = TABLES[lang];
    return {
      lang,
      rtl: lang === 'ur',
      setLang,
      t: (key, vars) => format(table[key], vars),
      tx: (key, fallback) => (key in table ? table[key as Key] : fallback),
    };
  }, [lang, setLang]);

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useT(): I18n {
  const value = useContext(Context);
  if (!value) throw new Error('useT outside I18nProvider');
  return value;
}

/** "3 min ago", in the chosen language. */
export function ago(t: I18n['t'], iso: string, now = Date.now()): string {
  const minutes = Math.floor((now - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return t('ago.now');
  if (minutes < 60) return t('ago.min', { n: minutes });
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return t('ago.hour', { n: hours });
  // Days after the first: "231 h ago" read as a sum to work out.
  const days = Math.floor(hours / 24);
  return days === 1 ? t('ago.yesterday') : t('ago.day', { n: days });
}

/** "Camera · Area", without saying the same name twice. */
export function placeLine(name: string | null, area: string | null): string {
  if (!name) return area ?? '';
  return area && area !== name ? `${name} · ${area}` : name;
}

/** What an assignment is: its class, or "Panic button" for a guard's alarm, whose class is unnamed. */
export function whatOf(tx: I18n['tx'], a: { crime_class: string; source: string }): string {
  if (a.source === 'PANIC' && a.crime_class === 'UNCLASSIFIED') return tx('source.PANIC', 'Panic button');
  return tx(`class.${a.crime_class}`, a.crime_class);
}
