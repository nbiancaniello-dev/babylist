import { useEffect, useRef, useState } from "react";
import {
  ExternalLink,
  Link2,
  ListChecks,
  Palette,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import {
  DEFAULT_LANGUAGE,
  LANGUAGE_OPTIONS,
  createTranslator,
  normalizeLanguage,
  useTranslation,
} from "../i18n/translations";
import { BABY_THEMES } from "../themes";
import { AddItemForm } from "./AddItemForm";
import { LoginForm } from "./LoginForm";
import { ShareLinkButton } from "./ShareLinkButton";

export function SettingsPage({
  settings,
  items,
  isAuthenticated,
  currentParent,
  initialAuthMode = "login",
  onAuthenticated,
  onSettingsSaved,
  onThemePreview,
  onLanguagePreview,
  onOpenPublicWishlist,
  onItemCreated,
  onItemUpdated,
  onItemDeleted,
}) {
  const { language, t, tSex, tCategory, tTheme, formatShortDate } = useTranslation();
  const [activeTab, setActiveTab] = useState("baby");
  const [form, setForm] = useState({
    baby_name: settings.baby_name,
    baby_sex: settings.baby_sex,
    theme: settings.theme,
    due_date: settings.due_date || "",
    welcome_message: settings.welcome_message,
    language: normalizeLanguage(settings.language),
  });
  const dirtyFieldsRef = useRef(new Set());
  const langRequestSeqRef = useRef(0);
  const inFlightLangRef = useRef(false);

  const [savingSettings, setSavingSettings] = useState(false);
  const [settingsMsg, setSettingsMsg] = useState("");
  const [settingsErr, setSettingsErr] = useState("");
  const [regeneratingLink, setRegeneratingLink] = useState(false);
  const [shareMsg, setShareMsg] = useState("");
  const [shareErr, setShareErr] = useState("");
  const [busyItemId, setBusyItemId] = useState(null);

  const [parents, setParents] = useState([]);
  const [parentsLoading, setParentsLoading] = useState(false);
  const [parentsErr, setParentsErr] = useState("");
  const [parentsMsg, setParentsMsg] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviting, setInviting] = useState(false);
  const [removingParentId, setRemovingParentId] = useState(null);

  useEffect(() => {
    const dirty = dirtyFieldsRef.current;
    setForm((prev) => ({
      baby_name: dirty.has("baby_name") ? prev.baby_name : settings.baby_name,
      baby_sex: dirty.has("baby_sex") ? prev.baby_sex : settings.baby_sex,
      theme: dirty.has("theme") ? prev.theme : settings.theme,
      due_date: dirty.has("due_date") ? prev.due_date : settings.due_date || "",
      welcome_message: dirty.has("welcome_message")
        ? prev.welcome_message
        : settings.welcome_message,
      language: inFlightLangRef.current
        ? prev.language
        : normalizeLanguage(settings.language || DEFAULT_LANGUAGE),
    }));
  }, [settings]);

  useEffect(() => {
    let cancelled = false;

    async function loadParents() {
      if (!isAuthenticated) {
        setParents([]);
        setParentsErr("");
        setParentsMsg("");
        return;
      }

      setParentsLoading(true);
      setParentsErr("");
      try {
        const list = await api.getParents();
        if (!cancelled) {
          setParents(list || []);
        }
      } catch (err) {
        if (!cancelled) {
          setParentsErr(err.message || t("settings.loadParentsError"));
        }
      } finally {
        if (!cancelled) {
          setParentsLoading(false);
        }
      }
    }

    loadParents();
    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  if (!isAuthenticated) {
    return (
      <LoginForm
        onAuthenticated={onAuthenticated}
        language={language}
        initialMode={initialAuthMode}
      />
    );
  }

  function handleDraftChange(field, value) {
    dirtyFieldsRef.current.add(field);
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function handleThemeSelect(themeId) {
    dirtyFieldsRef.current.add("theme");
    setForm((prev) => ({ ...prev, theme: themeId }));
    onThemePreview(themeId);
  }

  async function handleLanguageSelect(nextLang) {
    const targetLang = normalizeLanguage(nextLang);
    if (
      targetLang === form.language &&
      !inFlightLangRef.current &&
      normalizeLanguage(settings.language) === targetLang
    ) {
      return;
    }

    setSettingsErr("");
    setSettingsMsg("");
    setForm((prev) => ({ ...prev, language: targetLang }));
    onLanguagePreview?.(targetLang);

    const reqId = ++langRequestSeqRef.current;
    inFlightLangRef.current = true;

    try {
      const updated = await api.updateSettings({
        baby_name: settings.baby_name,
        baby_sex: settings.baby_sex,
        theme: settings.theme,
        due_date: settings.due_date || null,
        welcome_message: settings.welcome_message,
        language: targetLang,
      });
      if (reqId !== langRequestSeqRef.current) {
        return;
      }
      inFlightLangRef.current = false;
      onSettingsSaved(updated, { preserveThemePreview: true });
    } catch (err) {
      if (reqId !== langRequestSeqRef.current) {
        return;
      }
      inFlightLangRef.current = false;
      const fallbackLang = normalizeLanguage(settings.language || DEFAULT_LANGUAGE);
      setForm((prev) => ({ ...prev, language: fallbackLang }));
      onLanguagePreview?.(null);
      setSettingsErr(
        err.message || createTranslator(fallbackLang).t("settings.languageSaveError")
      );
    }
  }

  async function handleSaveSettings(event) {
    event.preventDefault();
    setSavingSettings(true);
    setSettingsMsg("");
    setSettingsErr("");

    try {
      const updated = await api.updateSettings({
        baby_name: form.baby_name.trim(),
        baby_sex: form.baby_sex,
        theme: form.theme,
        due_date: form.due_date || null,
        welcome_message: form.welcome_message.trim(),
        language: form.language,
      });
      dirtyFieldsRef.current.clear();
      inFlightLangRef.current = false;
      langRequestSeqRef.current += 1;
      onSettingsSaved(updated);
      const savedTranslator = createTranslator(updated.language || form.language);
      setSettingsMsg(savedTranslator.t("settings.saveSuccess"));
    } catch (err) {
      setSettingsErr(err.message || t("settings.saveError"));
    } finally {
      setSavingSettings(false);
    }
  }

  async function handleRegenerateShareLink() {
    if (!window.confirm(t("settings.confirmRegenerateLink"))) {
      return;
    }

    setRegeneratingLink(true);
    setShareMsg("");
    setShareErr("");
    try {
      const updated = await api.regenerateShareLink();
      onSettingsSaved(updated, { preserveThemePreview: true });
      setShareMsg(t("settings.regenerateSuccess"));
    } catch (err) {
      setShareErr(err.message || t("settings.regenerateError"));
    } finally {
      setRegeneratingLink(false);
    }
  }

  async function handleUnreserve(itemId) {
    setBusyItemId(itemId);
    try {
      const updated = await api.unreserveItem(itemId);
      onItemUpdated(updated);
    } catch (err) {
      window.alert(err.message || t("settings.unreserveError"));
    } finally {
      setBusyItemId(null);
    }
  }

  async function handleDelete(item) {
    if (!window.confirm(t("settings.confirmDeleteItem", { title: item.title }))) {
      return;
    }
    setBusyItemId(item.id);
    try {
      await api.deleteItem(item.id);
      onItemDeleted(item.id);
    } catch (err) {
      window.alert(err.message || t("settings.deleteError"));
    } finally {
      setBusyItemId(null);
    }
  }

  async function handleInviteParent(event) {
    event.preventDefault();
    const cleanedEmail = inviteEmail.trim();
    if (!cleanedEmail) return;

    setInviting(true);
    setParentsErr("");
    setParentsMsg("");

    try {
      const created = await api.addParent(cleanedEmail);
      setParents((prev) => [...prev, created]);
      setInviteEmail("");
      setParentsMsg(t("settings.inviteSuccess", { email: created.email }));
    } catch (err) {
      setParentsErr(err.message || t("settings.inviteError"));
    } finally {
      setInviting(false);
    }
  }

  async function handleRemoveParent(parent) {
    if (!window.confirm(t("settings.confirmRemoveParent", { email: parent.email }))) {
      return;
    }
    setRemovingParentId(parent.id);
    setParentsErr("");
    setParentsMsg("");

    try {
      await api.removeParent(parent.id);
      setParents((prev) => prev.filter((p) => p.id !== parent.id));
      setParentsMsg(t("settings.removeParentSuccess", { email: parent.email }));
    } catch (err) {
      setParentsErr(err.message || t("settings.removeParentError"));
    } finally {
      setRemovingParentId(null);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div className="settings-header">
        <div>
          <h1 className="font-display" style={{ fontSize: "1.9rem" }}>
            {t("settings.title")}
          </h1>
          <p style={{ margin: 0, color: "var(--text-muted)" }}>{t("settings.subtitle")}</p>
        </div>
      </div>

      <div>
        <div className="tab-bar" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "baby"}
            className={`tab-btn ${activeTab === "baby" ? "active" : ""}`}
            onClick={() => setActiveTab("baby")}
          >
            <Palette size={16} />
            <span>{t("settings.tabBabyTheme")}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "items"}
            className={`tab-btn ${activeTab === "items" ? "active" : ""}`}
            onClick={() => setActiveTab("items")}
          >
            <ListChecks size={16} />
            <span>{t("settings.tabManageItems", { count: items.length })}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "parents"}
            className={`tab-btn ${activeTab === "parents" ? "active" : ""}`}
            onClick={() => setActiveTab("parents")}
          >
            <Users size={16} />
            <span>{t("settings.tabParentsAccess")}</span>
          </button>
        </div>

        {activeTab === "baby" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            {settings.share_id && (
              <section className="panel share-card">
                <div className="share-card-header">
                  <span className="brand-icon">
                    <Link2 size={18} />
                  </span>
                  <div>
                    <h2 className="font-display" style={{ fontSize: "1.2rem" }}>
                      {t("settings.shareCardTitle")}
                    </h2>
                    <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-muted)" }}>
                      {t("settings.shareCardSubtitle")}
                    </p>
                  </div>
                </div>

                {shareErr && (
                  <div className="alert alert-error" style={{ marginTop: 14 }}>
                    {shareErr}
                  </div>
                )}
                {shareMsg && (
                  <div className="alert alert-success" style={{ marginTop: 14 }}>
                    {shareMsg}
                  </div>
                )}

                <div className="form-field" style={{ marginTop: 16 }}>
                  <span className="form-label">{t("settings.shareUrlLabel")}</span>
                  <div className="share-url-row">
                    <code className="share-url-box" data-testid="share-url-display">
                      {`${window.location.origin}/b/${settings.share_id}`}
                    </code>
                    <div className="share-card-actions">
                      <ShareLinkButton
                        shareId={settings.share_id}
                        size="md"
                        language={language}
                      />
                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => onOpenPublicWishlist?.(settings.share_id)}
                      >
                        <ExternalLink size={15} />
                        <span>{t("settings.viewPublicPage")}</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost"
                        disabled={regeneratingLink}
                        onClick={handleRegenerateShareLink}
                      >
                        <RefreshCw size={15} />
                        <span>
                          {regeneratingLink
                            ? t("settings.regeneratingLink")
                            : t("settings.regenerateLink")}
                        </span>
                      </button>
                    </div>
                  </div>
                </div>
              </section>
            )}

            <form className="panel" onSubmit={handleSaveSettings}>
              {settingsErr && (
                <div className="alert alert-error" style={{ marginBottom: 16 }}>
                  {settingsErr}
                </div>
              )}
              {settingsMsg && (
                <div className="alert alert-success" style={{ marginBottom: 16 }}>
                  {settingsMsg}
                </div>
              )}

              <div className="form-grid">
                <div className="form-field">
                  <label className="form-label" htmlFor="baby-name">
                    {t("settings.babyNameLabel")}
                  </label>
                  <input
                    id="baby-name"
                    className="input"
                    type="text"
                    value={form.baby_name}
                    onChange={(e) => handleDraftChange("baby_name", e.target.value)}
                    placeholder={t("settings.babyNamePlaceholder")}
                    required
                  />
                </div>

                <div className="form-field">
                  <label className="form-label" htmlFor="due-date">
                    {t("settings.dueDateLabel")}
                  </label>
                  <input
                    id="due-date"
                    className="input"
                    type="date"
                    value={form.due_date}
                    onChange={(e) => handleDraftChange("due_date", e.target.value)}
                  />
                </div>

                <div className="form-field full">
                  <span className="form-label">{t("settings.babySexLabel")}</span>
                  <div className="sex-options">
                    {["boy", "girl", "surprise"].map((sex) => (
                      <button
                        key={sex}
                        type="button"
                        className={`choice-card ${form.baby_sex === sex ? "selected" : ""}`}
                        onClick={() => handleDraftChange("baby_sex", sex)}
                      >
                        {tSex(sex)}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="form-field full">
                  <span id="language-selector-label" className="form-label">
                    {t("settings.languageLabel")}
                  </span>
                  <div
                    className="sex-options"
                    style={{ gridTemplateColumns: "repeat(2, minmax(0, 1fr))" }}
                    role="radiogroup"
                    aria-labelledby="language-selector-label"
                  >
                    {LANGUAGE_OPTIONS.map((langOption) => (
                      <button
                        key={langOption.id}
                        type="button"
                        role="radio"
                        aria-checked={form.language === langOption.id}
                        className={`choice-card ${form.language === langOption.id ? "selected" : ""}`}
                        onClick={() => handleLanguageSelect(langOption.id)}
                      >
                        {langOption.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="form-field full">
                  <label className="form-label" htmlFor="welcome-message">
                    {t("settings.welcomeMessageLabel")}
                  </label>
                  <textarea
                    id="welcome-message"
                    className="textarea"
                    rows={3}
                    value={form.welcome_message}
                    onChange={(e) => handleDraftChange("welcome_message", e.target.value)}
                    required
                  />
                </div>

                <div className="form-field full">
                  <span className="form-label">{t("settings.themeLabel")}</span>
                  <div className="theme-grid">
                    {BABY_THEMES.map((theme) => {
                      const themeCopy = tTheme(theme.id);
                      return (
                        <button
                          key={theme.id}
                          type="button"
                          className={`theme-card ${form.theme === theme.id ? "selected" : ""}`}
                          onClick={() => handleThemeSelect(theme.id)}
                        >
                          <div className="swatch-row">
                            {theme.swatches.map((hex) => (
                              <span
                                key={hex}
                                className="swatch-dot"
                                style={{ backgroundColor: hex }}
                              />
                            ))}
                          </div>
                          <span className="theme-name">{themeCopy.name}</span>
                          <span className="theme-vibe">{themeCopy.vibe}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              <div style={{ marginTop: 22, display: "flex", justifyContent: "flex-end" }}>
                <button type="submit" className="btn btn-primary" disabled={savingSettings}>
                  <Save size={16} />
                  <span>{savingSettings ? t("settings.saving") : t("settings.saveButton")}</span>
                </button>
              </div>
            </form>
          </div>
        ) : activeTab === "items" ? (
          <div>
            <AddItemForm
              storageMode={settings.storage_mode}
              onItemCreated={onItemCreated}
              language={language}
            />

            <div className="admin-items-list">
              {items.length === 0 ? (
                <div className="empty-state">
                  <h3>{t("settings.emptyItemsTitle")}</h3>
                  <p>{t("settings.emptyItemsBody")}</p>
                </div>
              ) : (
                items.map((item) => (
                  <div key={item.id} className="admin-item-row">
                    <div className="admin-item-left">
                      {item.image_url ? (
                        <img className="admin-item-thumb" src={item.image_url} alt={item.title} />
                      ) : (
                        <div className="admin-item-thumb" />
                      )}
                      <div className="admin-item-info">
                        <div className="admin-item-title">{item.title}</div>
                        <div className="admin-item-sub">
                          {tCategory(item.category)}
                          {item.price ? ` · ${item.price}` : ""}
                          {item.storage_backend !== "none"
                            ? ` · ${t("settings.itemImageIn", { backend: item.storage_backend })}`
                            : ""}
                          {item.is_reserved
                            ? ` · ${t("settings.itemReservedBy", { name: item.reserved_by })}`
                            : ""}
                        </div>
                      </div>
                    </div>

                    <div className="admin-item-actions">
                      {item.is_reserved && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={busyItemId === item.id}
                          onClick={() => handleUnreserve(item.id)}
                        >
                          <RotateCcw size={14} />
                          <span>{t("settings.unreserve")}</span>
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        disabled={busyItemId === item.id}
                        onClick={() => handleDelete(item)}
                      >
                        <Trash2 size={14} />
                        <span>{t("settings.delete")}</span>
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <form className="panel" onSubmit={handleInviteParent}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
                <span className="brand-icon">
                  <UserPlus size={18} />
                </span>
                <div>
                  <h2 className="font-display" style={{ fontSize: "1.25rem" }}>
                    {t("settings.inviteTitle")}
                  </h2>
                  <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-muted)" }}>
                    {t("settings.inviteSubtitle")}
                  </p>
                </div>
              </div>

              {parentsErr && (
                <div className="alert alert-error" style={{ marginTop: 14 }}>
                  {parentsErr}
                </div>
              )}
              {parentsMsg && (
                <div className="alert alert-success" style={{ marginTop: 14 }}>
                  {parentsMsg}
                </div>
              )}

              <div className="invite-row" style={{ marginTop: 16 }}>
                <input
                  id="invite-coparent-email"
                  aria-label={t("settings.inviteEmailAria")}
                  className="input"
                  type="email"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder={t("settings.inviteEmailPlaceholder")}
                  required
                />
                <button type="submit" className="btn btn-primary" disabled={inviting}>
                  <UserPlus size={16} />
                  <span>
                    {inviting ? t("settings.addingParent") : t("settings.addCoParent")}
                  </span>
                </button>
              </div>
            </form>

            <div className="panel">
              <div className="parents-panel-header">
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <ShieldCheck size={18} style={{ color: "var(--accent-text)" }} />
                  <h2 className="font-display" style={{ fontSize: "1.2rem" }}>
                    {t("settings.registeredParentsTitle")}
                  </h2>
                </div>
                <span className="pill">
                  {parents.length === 1
                    ? t("settings.parentCountOne", { count: parents.length })
                    : t("settings.parentCountMany", { count: parents.length })}
                </span>
              </div>

              {parentsLoading ? (
                <div className="empty-state" style={{ padding: "28px 16px" }}>
                  <h3>{t("settings.loadingParents")}</h3>
                </div>
              ) : parents.length === 0 ? (
                <div className="empty-state" style={{ padding: "28px 16px" }}>
                  <h3>{t("settings.noParentsTitle")}</h3>
                  <p style={{ margin: 0 }}>{t("settings.noParentsBody")}</p>
                </div>
              ) : (
                <div className="parents-list">
                  {parents.map((parent) => {
                    const isSelf = parent.email === currentParent?.email;
                    const isOwnerRow = parent.role === "owner";
                    const canManageRemovals = currentParent?.role === "owner";
                    const isOnlyParent = parents.length <= 1;
                    const disableRemove =
                      !canManageRemovals ||
                      isSelf ||
                      isOwnerRow ||
                      isOnlyParent ||
                      removingParentId === parent.id;
                    const joinedLabel = formatShortDate(parent.created_at);

                    return (
                      <div key={parent.id} className="parent-row">
                        <div className="parent-row-info">
                          <div className="parent-email-line">
                            <span className="parent-email">{parent.email}</span>
                            <span
                              className={`role-pill ${
                                parent.role === "owner" ? "role-pill-owner" : "role-pill-coparent"
                              }`}
                            >
                              {parent.role === "owner"
                                ? t("settings.roleOwner")
                                : t("settings.roleCoParent")}
                            </span>
                            {isSelf && (
                              <span className="role-pill role-pill-self">
                                {t("settings.roleYou")}
                              </span>
                            )}
                          </div>
                          {joinedLabel && (
                            <div className="parent-meta">
                              {t("settings.addedDate", { date: joinedLabel })}
                            </div>
                          )}
                        </div>

                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          disabled={disableRemove}
                          title={
                            isOwnerRow
                              ? t("settings.tooltipOwner")
                              : !canManageRemovals
                              ? t("settings.tooltipNotOwner")
                              : isSelf
                              ? t("settings.tooltipSelf")
                              : isOnlyParent
                              ? t("settings.tooltipOnlyParent")
                              : t("settings.tooltipRemoveEmail", { email: parent.email })
                          }
                          onClick={() => handleRemoveParent(parent)}
                        >
                          <Trash2 size={14} />
                          <span>
                            {removingParentId === parent.id
                              ? t("settings.removingParent")
                              : t("settings.removeParent")}
                          </span>
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
