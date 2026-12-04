import { useEffect, useMemo, useState } from "react";
import { Baby, Search } from "lucide-react";
import { api, getStoredToken, setStoredToken } from "./api/client";
import { Header } from "./components/Header";
import { Hero } from "./components/Hero";
import { HomePortal } from "./components/HomePortal";
import { ItemCard } from "./components/ItemCard";
import { ReserveModal } from "./components/ReserveModal";
import { SettingsPage } from "./components/SettingsPage";
import {
  DEFAULT_LANGUAGE,
  TranslationProvider,
  createTranslator,
  normalizeLanguage,
} from "./i18n/translations";

const DEFAULT_SETTINGS = {
  share_id: null,
  baby_name: "Baby",
  baby_sex: "surprise",
  theme: "sage",
  due_date: null,
  welcome_message:
    "We are so excited to welcome our little one! Thank you for helping us prepare for this next chapter.",
  language: DEFAULT_LANGUAGE,
  storage_mode: "local",
  email_mode: "local",
};

function parseLocation(
  pathname = window.location.pathname,
  search = window.location.search
) {
  const cleanPath = pathname.replace(/\/+$/, "") || "/";
  const shareMatch = cleanPath.match(/^\/b\/([^/]+)$/);
  if (shareMatch) {
    let decodedShareId = shareMatch[1];
    try {
      decodedShareId = decodeURIComponent(shareMatch[1]);
    } catch {
      decodedShareId = shareMatch[1];
    }
    return {
      view: "public-wishlist",
      shareId: decodedShareId,
      authMode: "login",
      fullPath: `${pathname}${search}`,
    };
  }

  if (cleanPath === "/settings") {
    const params = new URLSearchParams(search);
    const authMode = params.get("mode") === "register" ? "register" : "login";
    return {
      view: "settings",
      shareId: null,
      authMode,
      fullPath: `${pathname}${search}`,
    };
  }

  return {
    view: "home",
    shareId: null,
    authMode: "login",
    fullPath: `${pathname}${search}`,
  };
}

export default function App() {
  const [route, setRoute] = useState(() => parseLocation());
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [previewTheme, setPreviewTheme] = useState(null);
  const [previewLanguage, setPreviewLanguage] = useState(null);
  const [portalLanguage, setPortalLanguage] = useState(DEFAULT_LANGUAGE);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(() =>
    route.view === "public-wishlist" || Boolean(getStoredToken())
  );
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState("");
  const [isAuthenticated, setIsAuthenticated] = useState(Boolean(getStoredToken()));
  const [currentParent, setCurrentParent] = useState(null);

  const [statusFilter, setStatusFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [reservingItem, setReservingItem] = useState(null);

  const isPortalContext =
    route.view === "home" ||
    (route.view === "settings" && !isAuthenticated) ||
    (route.view === "public-wishlist" && notFound);

  const activeTheme = isPortalContext
    ? "sage"
    : previewTheme || settings.theme || "sage";
  const activeLanguage = normalizeLanguage(
    isPortalContext
      ? portalLanguage
      : previewLanguage || settings.language || DEFAULT_LANGUAGE
  );
  const i18n = useMemo(() => createTranslator(activeLanguage), [activeLanguage]);

  const activeShareId = useMemo(() => {
    if (route.view === "public-wishlist") {
      if (notFound) {
        return isAuthenticated ? currentParent?.share_id || null : null;
      }
      return settings.share_id || route.shareId;
    }
    if (isAuthenticated) {
      return settings.share_id || currentParent?.share_id || null;
    }
    return null;
  }, [route.view, route.shareId, notFound, isAuthenticated, settings.share_id, currentParent]);

  useEffect(() => {
    document.documentElement.dataset.theme = activeTheme;
  }, [activeTheme]);

  useEffect(() => {
    document.documentElement.lang = activeLanguage;
  }, [activeLanguage]);

  useEffect(() => {
    document.title = isPortalContext
      ? i18n.t("app.portalPageTitle")
      : i18n.t("app.pageTitle", { name: settings.baby_name });
  }, [i18n, isPortalContext, settings.baby_name]);

  useEffect(() => {
    if (route.view !== "public-wishlist") {
      return undefined;
    }

    let meta = document.head.querySelector('meta[name="robots"]');
    let created = false;
    let hadPrevContent = false;
    let prevContent = "";

    if (!meta) {
      meta = document.createElement("meta");
      meta.setAttribute("name", "robots");
      document.head.appendChild(meta);
      created = true;
    } else if (meta.hasAttribute("content")) {
      hadPrevContent = true;
      prevContent = meta.getAttribute("content") || "";
    }

    meta.setAttribute("content", "noindex, nofollow");

    return () => {
      if (created) {
        meta.remove();
      } else if (hadPrevContent) {
        meta.setAttribute("content", prevContent);
      } else {
        meta.removeAttribute("content");
      }
    };
  }, [route.view]);

  useEffect(() => {
    function handlePopState() {
      setRoute(parseLocation());
      setPreviewTheme(null);
      setPreviewLanguage(null);
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    setStatusFilter("all");
    setCategoryFilter("all");
    setSearchQuery("");
    setReservingItem(null);
  }, [route.shareId]);

  useEffect(() => {
    let cancelled = false;

    async function loadRouteData() {
      const token = getStoredToken();

      if (route.view === "public-wishlist") {
        setLoading(true);
        setError("");
        setNotFound(false);

        try {
          const mePromise =
            token && !currentParent
              ? api.getMe().catch(() => null)
              : Promise.resolve(currentParent);
          const [publicData, me] = await Promise.all([
            api.getPublicWishlist(route.shareId),
            mePromise,
          ]);
          if (cancelled) return;

          if (token && me) {
            setCurrentParent(me);
            setIsAuthenticated(true);
          } else if (!token || me === null) {
            setCurrentParent(null);
            setIsAuthenticated(false);
          }

          setSettings({
            ...DEFAULT_SETTINGS,
            ...(publicData.settings || {}),
            language: normalizeLanguage(publicData.settings?.language || DEFAULT_LANGUAGE),
          });
          setItems(publicData.items || []);
          setNotFound(false);
        } catch (err) {
          if (cancelled) return;
          if (err.status === 404) {
            setNotFound(true);
            setSettings(DEFAULT_SETTINGS);
            setItems([]);
            setError("");
          } else {
            setSettings(DEFAULT_SETTINGS);
            setItems([]);
            setError(err.message || i18n.t("app.loadError"));
          }
        } finally {
          if (!cancelled) {
            setLoading(false);
          }
        }
        return;
      }

      if (route.view === "settings") {
        setNotFound(false);
        if (!token) {
          setIsAuthenticated(false);
          setCurrentParent(null);
          setSettings(DEFAULT_SETTINGS);
          setItems([]);
          setError("");
          setLoading(false);
          return;
        }

        setLoading(true);
        setError("");
        try {
          const [me, loadedSettings, loadedItems] = await Promise.all([
            api.getMe(),
            api.getSettings(),
            api.getItems(),
          ]);
          if (cancelled) return;

          setCurrentParent(me);
          setIsAuthenticated(true);
          setSettings({
            ...DEFAULT_SETTINGS,
            ...loadedSettings,
            language: normalizeLanguage(loadedSettings?.language || DEFAULT_LANGUAGE),
          });
          setItems(loadedItems || []);
        } catch (err) {
          if (cancelled) return;
          if (err.status === 401) {
            setStoredToken("");
            setIsAuthenticated(false);
            setCurrentParent(null);
            setSettings(DEFAULT_SETTINGS);
            setItems([]);
            setError("");
          } else {
            setSettings(DEFAULT_SETTINGS);
            setItems([]);
            setError(err.message || i18n.t("app.loadError"));
          }
        } finally {
          if (!cancelled) {
            setLoading(false);
          }
        }
        return;
      }

      // route.view === "home"
      setNotFound(false);
      if (!token) {
        setIsAuthenticated(false);
        setCurrentParent(null);
        setSettings(DEFAULT_SETTINGS);
        setItems([]);
        setError("");
        setLoading(false);
        return;
      }

      const knownShareId = currentParent?.share_id;
      if (knownShareId) {
        const target = `/b/${knownShareId}`;
        window.history.replaceState({}, "", target);
        setRoute(parseLocation(target, ""));
        return;
      }

      setLoading(true);
      setError("");
      try {
        const me = await api.getMe();
        if (cancelled) return;
        setCurrentParent(me);
        setIsAuthenticated(true);
        if (me?.share_id) {
          const target = `/b/${me.share_id}`;
          window.history.replaceState({}, "", target);
          setRoute(parseLocation(target, ""));
        } else {
          setLoading(false);
        }
      } catch (err) {
        if (cancelled) return;
        if (err.status === 401) {
          setStoredToken("");
          setIsAuthenticated(false);
          setCurrentParent(null);
          setSettings(DEFAULT_SETTINGS);
          setItems([]);
          setError("");
        } else {
          setError(err.message || i18n.t("app.loadError"));
        }
        setLoading(false);
      }
    }

    loadRouteData();
    return () => {
      cancelled = true;
    };
  }, [route.view, route.shareId, isAuthenticated]);

  function navigate(nextPath) {
    const currentFullPath = `${window.location.pathname}${window.location.search}`;
    if (nextPath !== currentFullPath) {
      window.history.pushState({}, "", nextPath);
      setRoute(parseLocation());
      setPreviewTheme(null);
      setPreviewLanguage(null);
    }
  }

  function handleAuthenticated(authResult) {
    setStoredToken(authResult.access_token);
    setCurrentParent({
      email: authResult.email,
      role: authResult.role,
      baby_id: authResult.baby_id,
      share_id: authResult.share_id,
    });
    setLoading(true);
    setError("");
    setIsAuthenticated(true);
  }

  function handleLogout() {
    setPortalLanguage(activeLanguage);
    setStoredToken("");
    setIsAuthenticated(false);
    setCurrentParent(null);
    setPreviewTheme(null);
    setPreviewLanguage(null);
    setSettings(DEFAULT_SETTINGS);
    setItems([]);
    setNotFound(false);
    setError("");
    if (window.location.pathname !== "/" || window.location.search) {
      window.history.pushState({}, "", "/");
    }
    setRoute(parseLocation("/", ""));
  }

  async function handleConfirmReserve(itemId, payload) {
    const targetShareId = route.shareId || settings.share_id;
    const updated = await api.reservePublicItem(targetShareId, itemId, payload);
    setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
    setReservingItem(null);
  }

  const categories = useMemo(() => {
    const unique = new Set(items.map((item) => item.category));
    return ["all", ...Array.from(unique)];
  }, [items]);

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (statusFilter === "available" && item.is_reserved) return false;
      if (statusFilter === "reserved" && !item.is_reserved) return false;
      if (categoryFilter !== "all" && item.category !== categoryFilter) return false;
      if (q) {
        const haystack =
          `${item.title} ${item.category} ${i18n.tCategory(item.category)} ${item.notes || ""}`.toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });
  }, [items, statusFilter, categoryFilter, searchQuery, i18n]);

  return (
    <TranslationProvider language={activeLanguage}>
      <div className="app-shell">
        <Header
          babyName={settings.baby_name}
          activeShareId={activeShareId}
          routeView={route.view}
          showPortalBrand={isPortalContext}
          onNavigate={navigate}
          isAuthenticated={isAuthenticated}
          onLogout={handleLogout}
          language={activeLanguage}
        />

        <main className="main-content">
          <div className="container">
            {error && (
              <div className="alert alert-error" style={{ marginBottom: 20 }}>
                {error}
              </div>
            )}

            {loading ? (
              <div className="empty-state">
                <h3>{i18n.t("app.loadingWishlist", { name: settings.baby_name })}</h3>
              </div>
            ) : route.view === "settings" ? (
              <SettingsPage
                settings={settings}
                items={items}
                isAuthenticated={isAuthenticated}
                currentParent={currentParent}
                initialAuthMode={route.authMode}
                onAuthenticated={handleAuthenticated}
                onSettingsSaved={(updated, options = {}) => {
                  setSettings((prev) => ({
                    ...prev,
                    ...updated,
                    language: normalizeLanguage(updated?.language || prev.language),
                  }));
                  if (updated?.share_id) {
                    setCurrentParent((prev) =>
                      prev ? { ...prev, share_id: updated.share_id } : prev
                    );
                  }
                  if (!options.preserveThemePreview) {
                    setPreviewTheme(null);
                  }
                  setPreviewLanguage(null);
                }}
                onThemePreview={(themeId) => setPreviewTheme(themeId)}
                onLanguagePreview={(lang) => setPreviewLanguage(lang)}
                onOpenPublicWishlist={(shareId) => navigate(`/b/${shareId}`)}
                onItemCreated={(created) => setItems((prev) => [created, ...prev])}
                onItemUpdated={(updated) =>
                  setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)))
                }
                onItemDeleted={(deletedId) =>
                  setItems((prev) => prev.filter((it) => it.id !== deletedId))
                }
              />
            ) : route.view === "public-wishlist" ? (
              notFound ? (
                <div className="empty-state">
                  <div
                    className="brand-icon"
                    style={{ margin: "0 auto 14px", width: 48, height: 48 }}
                  >
                    <Baby size={24} />
                  </div>
                  <h3>{i18n.t("publicWishlist.notFoundTitle")}</h3>
                  <p style={{ maxWidth: 460, margin: "0 auto 18px" }}>
                    {i18n.t("publicWishlist.notFoundBody")}
                  </p>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => navigate("/")}
                  >
                    {i18n.t("publicWishlist.backHome")}
                  </button>
                </div>
              ) : (
                <>
                  <Hero settings={settings} items={items} language={activeLanguage} />

                  <div className="toolbar">
                    <div
                      className="filter-tabs"
                      role="group"
                      aria-label={i18n.t("app.filterByStatusAria")}
                    >
                      {[
                        { id: "all", label: i18n.t("app.filterAll", { count: items.length }) },
                        {
                          id: "available",
                          label: i18n.t("app.filterAvailable", {
                            count: items.filter((i) => !i.is_reserved).length,
                          }),
                        },
                        {
                          id: "reserved",
                          label: i18n.t("app.filterReserved", {
                            count: items.filter((i) => i.is_reserved).length,
                          }),
                        },
                      ].map((tab) => (
                        <button
                          key={tab.id}
                          type="button"
                          className={`filter-tab ${statusFilter === tab.id ? "active" : ""}`}
                          onClick={() => setStatusFilter(tab.id)}
                        >
                          {tab.label}
                        </button>
                      ))}
                    </div>

                    <div className="toolbar-controls">
                      <select
                        aria-label={i18n.t("app.filterByCategoryAria")}
                        className="select"
                        style={{ width: "auto", minWidth: 150 }}
                        value={categoryFilter}
                        onChange={(e) => setCategoryFilter(e.target.value)}
                      >
                        {categories.map((cat) => (
                          <option key={cat} value={cat}>
                            {cat === "all" ? i18n.t("app.allCategories") : i18n.tCategory(cat)}
                          </option>
                        ))}
                      </select>

                      <div className="search-wrap">
                        <Search size={16} />
                        <input
                          className="input"
                          type="search"
                          aria-label={i18n.t("app.searchPlaceholder")}
                          placeholder={i18n.t("app.searchPlaceholder")}
                          value={searchQuery}
                          onChange={(e) => setSearchQuery(e.target.value)}
                        />
                      </div>
                    </div>
                  </div>

                  {filteredItems.length === 0 ? (
                    <div className="empty-state">
                      <h3>
                        {items.length === 0
                          ? i18n.t("app.emptyWishlistTitle")
                          : i18n.t("app.emptyFilteredTitle")}
                      </h3>
                      <p>
                        {items.length === 0
                          ? i18n.t("app.emptyWishlistBody")
                          : i18n.t("app.emptyFilteredBody")}
                      </p>
                    </div>
                  ) : (
                    <div className="items-grid">
                      {filteredItems.map((item) => (
                        <ItemCard
                          key={item.id}
                          item={item}
                          onReserveClick={(selected) => setReservingItem(selected)}
                          language={activeLanguage}
                        />
                      ))}
                    </div>
                  )}
                </>
              )
            ) : (
              <HomePortal
                language={activeLanguage}
                onLanguageChange={(nextLang) => setPortalLanguage(normalizeLanguage(nextLang))}
                onNavigate={navigate}
              />
            )}
          </div>
        </main>

        <footer className="footer">
          {isPortalContext
            ? i18n.t("app.portalFooter")
            : i18n.t("app.footer", { name: settings.baby_name })}
        </footer>

        <ReserveModal
          item={reservingItem}
          onClose={() => setReservingItem(null)}
          onConfirm={handleConfirmReserve}
          language={activeLanguage}
        />
      </div>
    </TranslationProvider>
  );
}
