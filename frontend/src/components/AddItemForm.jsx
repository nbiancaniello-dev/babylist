import { useState } from "react";
import { ImagePlus, Link2, Plus, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useTranslation } from "../i18n/translations";
import { ITEM_CATEGORIES } from "../themes";

const INITIAL_FORM = {
  url: "",
  title: "",
  price: "",
  category: "Essentials",
  priority: "medium",
  notes: "",
  image_url: "",
  image_storage_key: "",
  storage_backend: "none",
};

export function AddItemForm({ storageMode, onItemCreated, language }) {
  const { t, tCategory, tPriority } = useTranslation(language);
  const [form, setForm] = useState(INITIAL_FORM);
  const [fetching, setFetching] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [warning, setWarning] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function handleFetchPreview() {
    if (!form.url.trim()) {
      setError(t("addItem.pasteUrlFirst"));
      return;
    }

    setFetching(true);
    setError("");
    setWarning("");
    setSuccess("");

    try {
      const preview = await api.previewLink(form.url.trim());
      setForm((prev) => ({
        ...prev,
        url: preview.url || prev.url,
        title: preview.title || prev.title,
        price: preview.price || prev.price,
        image_url: preview.image_url || prev.image_url,
        image_storage_key: "",
        storage_backend: "none",
        notes: prev.notes || preview.description || "",
      }));
      if (preview.warning) {
        setWarning(preview.warning);
      }
    } catch (err) {
      setError(err.message || t("addItem.validateUrlError"));
    } finally {
      setFetching(false);
    }
  }

  async function handleFileUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setError("");
    try {
      const uploaded = await api.uploadImage(file);
      setForm((prev) => ({
        ...prev,
        image_url: uploaded.image_url,
        image_storage_key: uploaded.image_storage_key,
        storage_backend: uploaded.storage_backend,
      }));
    } catch (err) {
      setError(err.message || t("addItem.uploadError"));
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const created = await api.createItem({
        url: form.url.trim(),
        title: form.title.trim(),
        price: form.price.trim() || null,
        category: form.category,
        priority: form.priority,
        notes: form.notes.trim() || null,
        image_url: form.image_url.trim() || null,
        image_storage_key: form.image_storage_key || null,
        storage_backend: form.storage_backend || "none",
      });
      onItemCreated(created);
      setForm(INITIAL_FORM);
      setWarning("");
      setSuccess(
        created.storage_backend === "s3"
          ? t("addItem.addedS3")
          : created.storage_backend === "local"
            ? t("addItem.addedLocal")
            : t("addItem.addedNone")
      );
    } catch (err) {
      setError(err.message || t("addItem.createError"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="panel" style={{ padding: 22 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 12,
          marginBottom: 14,
          flexWrap: "wrap",
        }}
      >
        <div>
          <h3 className="font-display">{t("addItem.heading")}</h3>
          <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-muted)" }}>
            {storageMode === "s3" ? t("addItem.subtitleS3") : t("addItem.subtitleLocal")}
          </p>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" style={{ marginBottom: 14 }}>
          {error}
        </div>
      )}
      {warning && (
        <div className="alert alert-warn" style={{ marginBottom: 14 }}>
          {warning}
        </div>
      )}
      {success && (
        <div className="alert alert-success" style={{ marginBottom: 14 }}>
          {success}
        </div>
      )}

      <div className="form-grid">
        <div className="form-field full">
          <label className="form-label" htmlFor="item-url">
            {t("addItem.urlLabel")}
          </label>
          <div className="url-fetch-row">
            <input
              id="item-url"
              className="input"
              type="url"
              value={form.url}
              onChange={(e) => setForm((prev) => ({ ...prev, url: e.target.value }))}
              placeholder={t("addItem.urlPlaceholder")}
              required
            />
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleFetchPreview}
              disabled={fetching}
            >
              <Sparkles size={16} />
              <span>{fetching ? t("addItem.checking") : t("addItem.fetchDetails")}</span>
            </button>
          </div>
        </div>

        {(form.image_url || form.title) && (
          <div className="form-field full">
            <div className="preview-strip">
              {form.image_url ? (
                <img className="preview-thumb" src={form.image_url} alt={t("addItem.previewAlt")} />
              ) : (
                <div
                  className="preview-thumb"
                  style={{ display: "flex", alignItems: "center", justifyContent: "center" }}
                >
                  <Link2 size={22} />
                </div>
              )}
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontWeight: 700, fontSize: "0.94rem" }}>
                  {form.title || t("addItem.readyToCustomize")}
                </div>
                <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                  {form.image_storage_key
                    ? t("addItem.uploadedImageReady", { backend: form.storage_backend })
                    : form.image_url
                      ? t("addItem.imageUrlDetected")
                      : t("addItem.noImageFoundYet")}
                </div>
              </div>
            </div>
          </div>
        )}

        <div className="form-field">
          <label className="form-label" htmlFor="item-title">
            {t("addItem.titleLabel")}
          </label>
          <input
            id="item-title"
            className="input"
            type="text"
            value={form.title}
            onChange={(e) => setForm((prev) => ({ ...prev, title: e.target.value }))}
            placeholder={t("addItem.titlePlaceholder")}
            required
          />
        </div>

        <div className="form-field">
          <label className="form-label" htmlFor="item-price">
            {t("addItem.priceLabel")}
          </label>
          <input
            id="item-price"
            className="input"
            type="text"
            value={form.price}
            onChange={(e) => setForm((prev) => ({ ...prev, price: e.target.value }))}
            placeholder={t("addItem.pricePlaceholder")}
          />
        </div>

        <div className="form-field">
          <label className="form-label" htmlFor="item-category">
            {t("addItem.categoryLabel")}
          </label>
          <select
            id="item-category"
            className="select"
            value={form.category}
            onChange={(e) => setForm((prev) => ({ ...prev, category: e.target.value }))}
          >
            {ITEM_CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {tCategory(cat)}
              </option>
            ))}
          </select>
        </div>

        <div className="form-field">
          <label className="form-label" htmlFor="item-priority">
            {t("addItem.priorityLabel")}
          </label>
          <select
            id="item-priority"
            className="select"
            value={form.priority}
            onChange={(e) => setForm((prev) => ({ ...prev, priority: e.target.value }))}
          >
            <option value="must_have">{tPriority("must_have")}</option>
            <option value="medium">{tPriority("medium")}</option>
            <option value="nice_to_have">{tPriority("nice_to_have")}</option>
          </select>
        </div>

        <div className="form-field">
          <label className="form-label" htmlFor="item-image-url">
            {t("addItem.imageUrlLabel")}
          </label>
          <input
            id="item-image-url"
            className="input"
            type="text"
            value={form.image_url}
            onChange={(e) =>
              setForm((prev) => ({
                ...prev,
                image_url: e.target.value,
                image_storage_key: "",
                storage_backend: "none",
              }))
            }
            placeholder={t("addItem.imageUrlPlaceholder")}
          />
        </div>

        <div className="form-field">
          <label className="form-label" htmlFor="item-image-file">
            {t("addItem.uploadLabel")}
          </label>
          <label
            htmlFor="item-image-file"
            className="btn btn-secondary"
            style={{ justifyContent: "flex-start" }}
          >
            <ImagePlus size={16} />
            <span>{uploading ? t("addItem.uploading") : t("addItem.chooseImage")}</span>
          </label>
          <input
            id="item-image-file"
            type="file"
            accept="image/*"
            onChange={handleFileUpload}
            style={{ display: "none" }}
          />
        </div>

        <div className="form-field full">
          <label className="form-label" htmlFor="item-notes">
            {t("addItem.notesLabel")}
          </label>
          <textarea
            id="item-notes"
            className="textarea"
            rows={2}
            value={form.notes}
            onChange={(e) => setForm((prev) => ({ ...prev, notes: e.target.value }))}
            placeholder={t("addItem.notesPlaceholder")}
          />
        </div>
      </div>

      <div style={{ marginTop: 16, display: "flex", justifyContent: "flex-end" }}>
        <button type="submit" className="btn btn-primary" disabled={saving || uploading}>
          <Plus size={17} />
          <span>{saving ? t("addItem.saving") : t("addItem.submit")}</span>
        </button>
      </div>
    </form>
  );
}
