import { Calendar, Heart, Sparkles } from "lucide-react";
import { useTranslation } from "../i18n/translations";
import { ShareLinkButton } from "./ShareLinkButton";

export function Hero({ settings, items, language }) {
  const { t, tSex, formatDueDate } = useTranslation(language || settings?.language);
  const totalCount = items.length;
  const reservedCount = items.filter((item) => item.is_reserved).length;
  const percent = totalCount > 0 ? Math.round((reservedCount / totalCount) * 100) : 0;

  const welcomeTitleKey =
    settings.baby_sex === "boy"
      ? "hero.welcomeTitleBoy"
      : settings.baby_sex === "girl"
        ? "hero.welcomeTitleGirl"
        : "hero.welcomeTitle";

  return (
    <section className="hero-card">
      <div className="hero-top-row">
        <div className="hero-top-meta">
          <span className="pill">
            <Sparkles size={14} />
            <span>{tSex(settings.baby_sex)}</span>
          </span>
          {settings.due_date && (
            <span className="pill">
              <Calendar size={14} />
              <span>{t("hero.expectedDate", { date: formatDueDate(settings.due_date) })}</span>
            </span>
          )}
        </div>

        {settings.share_id && (
          <ShareLinkButton shareId={settings.share_id} language={language || settings?.language} />
        )}
      </div>

      <h1 className="hero-title">{t(welcomeTitleKey, { name: settings.baby_name })}</h1>
      <p className="hero-subtitle">{settings.welcome_message}</p>

      <div className="progress-card">
        <div className="progress-header">
          <span>
            <Heart size={14} style={{ verticalAlign: "-2px", marginRight: 6 }} />
            {t("hero.giftingProgress")}
          </span>
          <span>
            {t(totalCount === 1 ? "hero.progressSingle" : "hero.progressPlural", {
              reserved: reservedCount,
              total: totalCount,
            })}
          </span>
        </div>
        <div className="progress-track" aria-label={t("hero.progressAria")}>
          <div className="progress-fill" style={{ width: `${percent}%` }} />
        </div>
      </div>
    </section>
  );
}
