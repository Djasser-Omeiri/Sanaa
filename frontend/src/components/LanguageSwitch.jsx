import { useTranslation } from "react-i18next";

export default function LanguageSwitch() {
  const { t, i18n } = useTranslation();

  return (
    <select
      value={i18n.language}
      onChange={(e) => i18n.changeLanguage(e.target.value)}
      aria-label={t("lang.label")}
    >
      <option value="ar">{t("lang.ar")}</option>
      <option value="fr">{t("lang.fr")}</option>
      <option value="en">{t("lang.en")}</option>
    </select>
  );
}