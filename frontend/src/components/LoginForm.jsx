import { useEffect, useState } from "react";
import { ArrowLeft, KeyRound, Mail, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useTranslation } from "../i18n/translations";

export function LoginForm({ onAuthenticated, language, initialMode = "login" }) {
  const { t } = useTranslation(language);
  const [authStatus, setAuthStatus] = useState(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState("");

  const [step, setStep] = useState("email");
  const [mode, setMode] = useState(initialMode === "register" ? "register" : "login");
  const [email, setEmail] = useState("");
  const [targetEmail, setTargetEmail] = useState("");
  const [activeMode, setActiveMode] = useState("login");
  const [code, setCode] = useState("");
  const [devCode, setDevCode] = useState(null);
  const [expiresInSeconds, setExpiresInSeconds] = useState(600);

  const [submitting, setSubmitting] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState("");
  const [infoMsg, setInfoMsg] = useState("");

  useEffect(() => {
    setMode(initialMode === "register" ? "register" : "login");
  }, [initialMode]);

  async function loadAuthStatus() {
    setStatusLoading(true);
    setStatusError("");
    try {
      const status = await api.getAuthStatus();
      setAuthStatus(status);
      if (status.registration_open === false) {
        setMode("login");
      }
    } catch (err) {
      setStatusError(err.message || t("login.statusError"));
    } finally {
      setStatusLoading(false);
    }
  }

  useEffect(() => {
    loadAuthStatus();
  }, []);

  const registrationOpen = authStatus ? authStatus.registration_open !== false : true;
  const effectiveMode = registrationOpen ? mode : "login";
  const isRegisterMode = effectiveMode === "register";

  function handleSelectMode(nextMode) {
    if (nextMode === "register" && !registrationOpen) return;
    setMode(nextMode);
    setError("");
    setInfoMsg("");
  }

  async function handleRequestCode(event) {
    event.preventDefault();
    const cleanedEmail = email.trim();
    if (!cleanedEmail) return;

    setSubmitting(true);
    setError("");
    setInfoMsg("");

    try {
      const res = await api.requestCode(cleanedEmail, effectiveMode);
      setTargetEmail(res.email || cleanedEmail);
      setActiveMode(res.mode || effectiveMode);
      setDevCode(res.dev_code || null);
      setExpiresInSeconds(res.expires_in_seconds || 600);
      setCode("");
      setStep("verify");
    } catch (err) {
      if (err.status === 403) {
        loadAuthStatus();
      }
      setError(err.message || t("login.requestCodeError"));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResendCode() {
    setResending(true);
    setError("");
    setInfoMsg("");

    try {
      const res = await api.requestCode(targetEmail, activeMode);
      setDevCode(res.dev_code || null);
      setExpiresInSeconds(res.expires_in_seconds || 600);
      setInfoMsg(t("login.resendSuccess"));
    } catch (err) {
      setError(err.message || t("login.resendError"));
    } finally {
      setResending(false);
    }
  }

  async function handleVerifyCode(event) {
    event.preventDefault();
    const cleanedCode = code.replace(/\D/g, "").slice(0, 6);
    if (cleanedCode.length !== 6) {
      setError(t("login.invalidCodeError"));
      return;
    }

    setSubmitting(true);
    setError("");
    setInfoMsg("");

    try {
      const result = await api.verifyCode(targetEmail, cleanedCode);
      await onAuthenticated(result);
    } catch (err) {
      setError(err.message || t("login.verifyError"));
    } finally {
      setSubmitting(false);
    }
  }

  function handleBackToEmail() {
    setStep("email");
    setCode("");
    setDevCode(null);
    setError("");
    setInfoMsg("");
    loadAuthStatus();
  }

  if (statusLoading) {
    return (
      <div className="panel login-card">
        <div className="empty-state" style={{ padding: "28px 16px", border: "none" }}>
          <h3>{t("login.checkingAccess")}</h3>
          <p style={{ margin: 0 }}>{t("login.preparingSignIn")}</p>
        </div>
      </div>
    );
  }

  if (statusError) {
    return (
      <div className="panel login-card">
        <div className="alert alert-error" style={{ marginBottom: 14 }}>
          {statusError}
        </div>
        <button type="button" className="btn btn-secondary" onClick={loadAuthStatus}>
          <RefreshCw size={16} />
          <span>{t("login.tryAgain")}</span>
        </button>
      </div>
    );
  }

  const expiryMinutes = Math.max(1, Math.round(expiresInSeconds / 60));

  return (
    <div className="panel login-card">
      {step === "email" && (
        <div
          className="auth-mode-toggle"
          role="group"
          aria-label={t("login.modeToggleAria")}
        >
          <button
            type="button"
            className={`auth-mode-btn ${isRegisterMode ? "active" : ""}`}
            aria-pressed={isRegisterMode}
            disabled={!registrationOpen}
            onClick={() => handleSelectMode("register")}
          >
            {t("login.tabRegister")}
          </button>
          <button
            type="button"
            className={`auth-mode-btn ${!isRegisterMode ? "active" : ""}`}
            aria-pressed={!isRegisterMode}
            onClick={() => handleSelectMode("login")}
          >
            {t("login.tabSignIn")}
          </button>
        </div>
      )}

      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
        <span className="brand-icon">
          {step === "verify" ? (
            <KeyRound size={18} />
          ) : isRegisterMode ? (
            <Sparkles size={18} />
          ) : (
            <ShieldCheck size={18} />
          )}
        </span>
        <div>
          <h2 className="font-display">
            {step === "verify"
              ? t("login.verifyTitle")
              : isRegisterMode
              ? t("login.registerTitle")
              : t("login.signInTitle")}
          </h2>
          <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--text-muted)" }}>
            {step === "verify"
              ? t("login.verifySubtitle", { email: targetEmail, minutes: expiryMinutes })
              : isRegisterMode
              ? t("login.registerSubtitle")
              : t("login.signInSubtitle")}
          </p>
        </div>
      </div>

      {step === "email" && !registrationOpen && (
        <div className="alert alert-warn" style={{ marginTop: 12, marginBottom: 4 }}>
          {t("login.registrationClosed")}
        </div>
      )}

      {step === "email" && isRegisterMode && (
        <div className="alert alert-success" style={{ marginTop: 12, marginBottom: 4 }}>
          {t("login.multiFamilyBanner")}
        </div>
      )}

      {error && (
        <div className="alert alert-error" style={{ margin: "14px 0" }}>
          {error}
        </div>
      )}

      {infoMsg && (
        <div className="alert alert-success" style={{ margin: "14px 0" }}>
          {infoMsg}
        </div>
      )}

      {step === "email" ? (
        <form
          onSubmit={handleRequestCode}
          style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 16 }}
        >
          <div className="form-field">
            <label className="form-label" htmlFor="parent-email">
              {t("login.emailLabel")}
            </label>
            <input
              id="parent-email"
              className="input"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t("login.emailPlaceholder")}
              required
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            <Mail size={16} />
            <span>
              {submitting
                ? t("login.sendingCode")
                : isRegisterMode
                ? t("login.registerAndSend")
                : t("login.sendCode")}
            </span>
          </button>
        </form>
      ) : (
        <form
          onSubmit={handleVerifyCode}
          style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 16 }}
        >
          {devCode && (
            <div className="dev-otp-banner">
              <div className="dev-otp-text">
                <span className="dev-otp-label">{t("login.devBannerLabel")}</span>
                <span>
                  {t("login.devBannerCodePrefix")}
                  <code className="dev-otp-code">{devCode}</code>
                </span>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  setCode(devCode);
                  setError("");
                }}
              >
                {t("login.fillCode")}
              </button>
            </div>
          )}

          <div className="form-field">
            <label className="form-label" htmlFor="otp-code">
              {t("login.otpLabel")}
            </label>
            <input
              id="otp-code"
              className="input otp-input"
              type="text"
              inputMode="numeric"
              maxLength={6}
              autoComplete="one-time-code"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder={t("login.otpPlaceholder")}
              autoFocus
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={submitting || resending || code.length !== 6}
          >
            <ShieldCheck size={16} />
            <span>{submitting ? t("login.verifying") : t("login.verifyAndContinue")}</span>
          </button>

          <div className="otp-secondary-actions">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={handleBackToEmail}
              disabled={submitting || resending}
            >
              <ArrowLeft size={15} />
              <span>{t("login.back")}</span>
            </button>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleResendCode}
              disabled={submitting || resending}
            >
              <RefreshCw size={14} />
              <span>{resending ? t("login.sending") : t("login.resendCode")}</span>
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
