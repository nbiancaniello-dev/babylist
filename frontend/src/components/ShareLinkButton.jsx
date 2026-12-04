import { useEffect, useRef, useState } from "react";
import { Check, Share2 } from "lucide-react";
import { useTranslation } from "../i18n/translations";

function fallbackCopyText(text) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.top = "-9999px";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.select();
  textarea.setSelectionRange(0, textarea.value.length);
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  } finally {
    document.body.removeChild(textarea);
  }
  return copied;
}

export function ShareLinkButton({ shareId, className = "", size = "sm", language }) {
  const { t } = useTranslation(language);
  const [copied, setCopied] = useState(false);
  const timerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  if (!shareId) return null;

  const shareUrl = `${window.location.origin}/b/${encodeURIComponent(shareId)}`;

  async function handleCopy() {
    let success = false;
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(shareUrl);
        success = true;
      } catch {
        success = fallbackCopyText(shareUrl);
      }
    } else {
      success = fallbackCopyText(shareUrl);
    }

    if (success) {
      setCopied(true);
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
      timerRef.current = setTimeout(() => {
        setCopied(false);
      }, 2500);
    }
  }

  const sizeClass = size === "sm" ? "btn-sm" : "";

  return (
    <button
      type="button"
      className={`btn btn-secondary share-link-btn ${copied ? "copied" : ""} ${sizeClass} ${className}`.trim()}
      onClick={handleCopy}
      aria-label={t("share.copyAria")}
    >
      {copied ? <Check size={15} /> : <Share2 size={15} />}
      <span>{copied ? t("share.linkCopied") : t("share.shareLink")}</span>
    </button>
  );
}
