import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import ar from "./ar.json";
import fr from "./fr.json";
import en from "./en.json";

const saved = localStorage.getItem("lang") || "fr";

i18n.use(initReactI18next).init({
  resources: { ar: { translation: ar }, fr: { translation: fr }, en: { translation: en } },
  lng: saved,
  fallbackLng: "fr",
  interpolation: { escapeValue: false },
});
function applyLang(lng) {
  document.documentElement.lang = lng;
  document.documentElement.dir = lng === "ar" ? "rtl" : "ltr";
  localStorage.setItem("lang", lng);
}

applyLang(saved);
i18n.on("languageChanged", applyLang);

export default i18n;