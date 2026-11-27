import { useState } from "react";
import { api } from "./api.js";
import "./AuthScreen.css";

/**
 * Combined login / signup screen. Toggles between the two modes rather
 * than being two separate routes — there's only one thing a signed-out
 * person can do here, so one screen with a mode switch keeps it simple.
 *
 * On success, calls onAuthenticated(user) so App.jsx can drop them
 * straight into the chat UI without a second round trip (api.login /
 * api.signup already stash the token).
 */
export default function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState("login"); // "login" | "signup"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const isSignup = mode === "signup";

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (isSignup && password.length < 8) {
      setError("Password needs at least 8 characters.");
      return;
    }

    setSubmitting(true);
    try {
      const user = isSignup
        ? await api.signup({ email, password, name })
        : await api.login({ email, password });
      onAuthenticated(user);
    } catch (err) {
      setError(err.message || "Something went wrong. Try again.");
    } finally {
      setSubmitting(false);
    }
  }

  function switchMode(nextMode) {
    setMode(nextMode);
    setError("");
  }

  return (
    <div className="auth-shell">
      <div className="auth-panel">
        <div className="auth-mark" aria-hidden="true">
          <svg viewBox="0 0 48 48" width="30" height="30">
            <path
              d="M24 4c9 5 15 5 18 5v15c0 12-8 18-18 20C14 42 6 36 6 24V9c3 0 9 0 18-5Z"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            />
            <path
              d="M24 15v18M15 24h18"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </div>

        <h1 className="auth-heading">
          {isSignup ? "Create your account" : "Welcome back"}
        </h1>
        <p className="auth-subheading">
          {isSignup
            ? "Your chats are saved to your account, so you can pick a conversation back up later."
            : "Sign in to see your saved chats and continue where you left off."}
        </p>

        <form className="auth-card" onSubmit={handleSubmit}>
          {isSignup && (
            <label className="auth-field">
              <span>Name</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Jordan Lee"
                autoComplete="name"
              />
            </label>
          )}

          <label className="auth-field">
            <span>Email</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              required
            />
          </label>

          <label className="auth-field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={isSignup ? "At least 8 characters" : "••••••••"}
              autoComplete={isSignup ? "new-password" : "current-password"}
              required
              minLength={isSignup ? 8 : undefined}
              maxLength={72}
            />
            {isSignup && <span className="auth-hint">8–72 characters</span>}
          </label>

          {error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}

          <button className="auth-submit" type="submit" disabled={submitting}>
            {submitting
              ? isSignup
                ? "Creating account…"
                : "Signing in…"
              : isSignup
              ? "Create account"
              : "Sign in"}
          </button>
        </form>

        <p className="auth-switch">
          {isSignup ? "Already have an account?" : "New here?"}{" "}
          <button
            type="button"
            className="auth-switch-link"
            onClick={() => switchMode(isSignup ? "login" : "signup")}
          >
            {isSignup ? "Sign in" : "Create an account"}
          </button>
        </p>
      </div>
    </div>
  );
}
