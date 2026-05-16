import { useState } from "react";
import { sendPhone, verifyCode, verifyPassword } from "../services/api";

export default function LoginPage({ onSuccess }) {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [step, setStep] = useState("phone");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSendPhone(event) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      await sendPhone(phone);
      setStep("code");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyCode(event) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      await verifyCode(phone, code);
      onSuccess(phone);
    } catch (err) {
      if (String(err.message).includes("двухэтапной верификации")) {
        setStep("password");
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyPassword(event) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      await verifyPassword(phone, password);
      onSuccess(phone);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4 md:p-8">
      <div className="panel-card w-full max-w-md p-8">
        <p className="mb-2 text-xs font-medium uppercase tracking-[0.12em] text-[var(--muted)]">Telegram AI Panel</p>
        <h1 className="mb-4 text-4xl leading-tight text-[var(--ink)]">Вход в систему</h1>
        {step === "phone" ? (
          <form onSubmit={handleSendPhone} className="space-y-3">
            <input
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              placeholder="+49..."
              className="field-input"
              required
            />
            <button disabled={loading} className="btn-primary w-full disabled:opacity-60">
              {loading ? "Отправка..." : "Отправить код"}
            </button>
          </form>
        ) : step === "code" ? (
          <form onSubmit={handleVerifyCode} className="space-y-3">
            <input
              value={code}
              onChange={(event) => setCode(event.target.value)}
              placeholder="Код из Telegram"
              className="field-input"
              required
            />
            <button disabled={loading} className="btn-primary w-full disabled:opacity-60">
              {loading ? "Проверка..." : "Войти"}
            </button>
            <button
              type="button"
              onClick={handleSendPhone}
              disabled={loading}
              className="w-full text-center text-sm text-[var(--muted)] hover:text-[var(--ink)] transition-colors"
            >
              Отправить код повторно
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyPassword} className="space-y-3">
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Пароль двухэтапной верификации"
              className="field-input"
              required
            />
            <button disabled={loading} className="btn-primary w-full disabled:opacity-60">
              {loading ? "Проверка..." : "Подтвердить пароль"}
            </button>
          </form>
        )}
        {error ? <p className="mt-3 text-sm text-[#ff7d7d]">{error}</p> : null}
      </div>
    </div>
  );
}
