import { Gift, Link2, LogIn, Palette, Sparkles } from "lucide-react";
import { LANGUAGE_OPTIONS, useTranslation } from "../i18n/translations";

export function HomePortal({ language, onLanguageChange, onNavigate }) {
  const { t } = useTranslation(language);

  return (
    <div className="portal-page">
      <section className="hero-card portal-hero">
        <div className="portal-top-bar">
          <span className="pill">
            <Sparkles size={14} />
            <span>{t("portal.badge")}</span>
          </span>

          <div
            className="lang-switcher"
            role="group"
            aria-label={t("portal.languageSwitcherAria")}
          >
            {LANGUAGE_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={`lang-pill ${language === opt.id ? "active" : ""}`}
                aria-pressed={language === opt.id}
                onClick={() => onLanguageChange(opt.id)}
              >
                {opt.id.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        <h1 className="hero-title">{t("portal.title")}</h1>
        <p className="hero-subtitle">{t("portal.subtitle")}</p>

        <div className="portal-actions">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => onNavigate("/settings?mode=register")}
          >
            <Sparkles size={16} />
            <span>{t("portal.createCta")}</span>
          </button>

          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onNavigate("/settings?mode=login")}
          >
            <LogIn size={16} />
            <span>{t("portal.signInCta")}</span>
          </button>
        </div>
      </section>

      <section className="portal-features-grid">
        <article className="panel portal-feature-card">
          <span className="brand-icon">
            <Link2 size={18} />
          </span>
          <h2 className="font-display">{t("portal.feature1Title")}</h2>
          <p>{t("portal.feature1Body")}</p>
        </article>

        <article className="panel portal-feature-card">
          <span className="brand-icon">
            <Gift size={18} />
          </span>
          <h2 className="font-display">{t("portal.feature2Title")}</h2>
          <p>{t("portal.feature2Body")}</p>
        </article>

        <article className="panel portal-feature-card">
          <span className="brand-icon">
            <Palette size={18} />
          </span>
          <h2 className="font-display">{t("portal.feature3Title")}</h2>
          <p>{t("portal.feature3Body")}</p>
        </article>
      </section>
    </div>
  );
}
