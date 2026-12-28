/**
 * Android'deki JavaScript motoru (Hermes) çoğul kurallarını içermeyebilir; 7 dilin metinleri buna dayanır
 * ("1 sporcu / 2 sporcu", Rusça ve Arapça çoğullar). Motor destekliyorsa bu dosya hiçbir şey değiştirmez.
 */
import "@formatjs/intl-locale/polyfill.js";
import "@formatjs/intl-pluralrules/polyfill.js";
import "@formatjs/intl-pluralrules/locale-data/ar.js";
import "@formatjs/intl-pluralrules/locale-data/de.js";
import "@formatjs/intl-pluralrules/locale-data/en.js";
import "@formatjs/intl-pluralrules/locale-data/es.js";
import "@formatjs/intl-pluralrules/locale-data/fr.js";
import "@formatjs/intl-pluralrules/locale-data/ru.js";
import "@formatjs/intl-pluralrules/locale-data/tr.js";
