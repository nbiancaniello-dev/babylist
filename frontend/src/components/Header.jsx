import { Baby, Gift, LogOut, Settings } from "lucide-react";
import { useTranslation } from "../i18n/translations";

export function Header({
  babyName,
  activeShareId,
  routeView,
  showPortalBrand = false,
  onNavigate,
  isAuthenticated,
  onLogout,
  language,
}) {
  const { t } = useTranslation(language);

  const brandHref = activeShareId ? `/b/${activeShareId}` : "/";

  return (
    <header className="site-header">
      <div className="container header-inner">
        <button type="button" className="brand-btn" onClick={() => onNavigate(brandHref)}>
          <span className="brand-icon">
            <Baby size={20} />
          </span>
          <span className="font-display">
            {showPortalBrand
              ? t("header.portalBrandTitle")
              : t("header.brandTitle", { name: babyName })}
          </span>
        </button>

        <nav className="header-nav" aria-label={t("header.navAria")}>
          {activeShareId && (
            <button
              type="button"
              className={`nav-pill ${routeView === "public-wishlist" ? "active" : ""}`}
              onClick={() => onNavigate(`/b/${activeShareId}`)}
            >
              <Gift size={16} />
              <span>{t("header.wishlist")}</span>
            </button>
          )}

          <button
            type="button"
            className={`nav-pill ${routeView === "settings" ? "active" : ""}`}
            onClick={() => onNavigate("/settings")}
          >
            <Settings size={16} />
            <span>{t("header.parentSettings")}</span>
          </button>

          {isAuthenticated && (
            <button
              type="button"
              className="nav-pill"
              onClick={onLogout}
              title={t("header.signOut")}
            >
              <LogOut size={16} />
              <span>{t("header.signOut")}</span>
            </button>
          )}
        </nav>
      </div>
    </header>
  );
}
