import { useState } from "react";
import { Gift, X } from "lucide-react";
import { useTranslation } from "../i18n/translations";

export function ReserveModal({ item, onClose, onConfirm, language }) {
  const { t } = useTranslation(language);
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  if (!item) return null;

  async function handleSubmit(event) {
    event.preventDefault();
    if (!name.trim()) {
      setError(t("reserveModal.nameRequiredError"));
      return;
    }

    setSubmitting(true);
    setError("");
    try {
      await onConfirm(item.id, {
        reserved_by: name.trim(),
        reserved_note: note.trim() || null,
      });
    } catch (err) {
      setError(err.message || t("reserveModal.reserveError"));
      setSubmitting(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="reserve-title">
      <div className="modal-card">
        <div className="modal-header">
          <h2 id="reserve-title" className="font-display">
            {t("reserveModal.title")}
          </h2>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={onClose}
            aria-label={t("reserveModal.closeAria")}
          >
            <X size={18} />
          </button>
        </div>

        <p style={{ color: "var(--text-muted)", marginTop: 0 }}>
          {t("reserveModal.descriptionBefore")}
          <strong>{item.title}</strong>
          {t("reserveModal.descriptionAfter")}
        </p>

        {error && (
          <div className="alert alert-error" style={{ marginBottom: 14 }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-field" style={{ marginBottom: 14 }}>
            <label className="form-label" htmlFor="reserve-name">
              {t("reserveModal.yourNameLabel")}
            </label>
            <input
              id="reserve-name"
              className="input"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("reserveModal.yourNamePlaceholder")}
              autoFocus
              required
            />
          </div>

          <div className="form-field">
            <label className="form-label" htmlFor="reserve-note">
              {t("reserveModal.noteLabel")}
            </label>
            <textarea
              id="reserve-note"
              className="textarea"
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={t("reserveModal.notePlaceholder")}
            />
          </div>

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              {t("reserveModal.cancel")}
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Gift size={16} />
              <span>{submitting ? t("reserveModal.reserving") : t("reserveModal.confirm")}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
