import { CheckCircle2, ExternalLink, Gift, ImageOff, Sparkles } from "lucide-react";
import { useTranslation } from "../i18n/translations";

function extractHostname(url, fallback) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return fallback;
  }
}

export function ItemCard({ item, onReserveClick, language }) {
  const { t, tPriority, tCategory } = useTranslation(language);
  const storeDomain = extractHostname(item.url, t("itemCard.storeFallback"));

  return (
    <article className={`item-card ${item.is_reserved ? "reserved" : ""}`}>
      <div className="item-media">
        {item.image_url ? (
          <img src={item.image_url} alt={item.title} loading="lazy" />
        ) : (
          <div className="item-placeholder">
            <ImageOff size={28} />
            <span>{t("itemCard.noPreviewImage")}</span>
          </div>
        )}

        <div className="item-badges">
          {item.priority === "must_have" ? (
            <span className="badge badge-must">
              <Sparkles size={12} />
              {tPriority("must_have")}
            </span>
          ) : (
            <span className="badge">{tPriority(item.priority)}</span>
          )}

          {item.is_reserved && (
            <span className="badge badge-reserved">
              <CheckCircle2 size={12} />
              {t("itemCard.reserved")}
            </span>
          )}
        </div>
      </div>

      <div className="item-body">
        <div className="item-meta-row">
          <span>{tCategory(item.category)}</span>
          <span>{storeDomain}</span>
        </div>

        <h3 className="item-title">{item.title}</h3>

        {item.price && <div className="item-price">{item.price}</div>}

        {item.notes && <p className="item-notes">{item.notes}</p>}

        {item.is_reserved && (
          <div className="reserved-banner">
            <strong>{t("itemCard.reservedBy", { name: item.reserved_by })}</strong>
            {item.reserved_note && <span>&ldquo;{item.reserved_note}&rdquo;</span>}
          </div>
        )}

        <div className="item-actions">
          <a
            className="btn btn-secondary btn-sm"
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            <ExternalLink size={15} />
            <span>{t("itemCard.viewStore")}</span>
          </a>

          {!item.is_reserved && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => onReserveClick(item)}
            >
              <Gift size={15} />
              <span>{t("itemCard.reserveGift")}</span>
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
