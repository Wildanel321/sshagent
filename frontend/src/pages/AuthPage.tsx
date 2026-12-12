import { useState } from "react";
import { AlertCircle, Loader2, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

export function AuthPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const login = useAuthStore((s) => s.login);
  const register = useAuthStore((s) => s.register);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to reach authentication service.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-zinc-950 p-4 text-zinc-100">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded border border-emerald-500/40 bg-emerald-500/10 font-mono text-sm font-bold text-emerald-400">
            &gt;_
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-wider text-zinc-100">AI SSH AGENT</h1>
            <p className="text-xs text-zinc-400">Manage Your Servers. Just Tell AI What to Do.</p>
          </div>
        </div>

        <Card className="border-zinc-800 bg-[#0d0e11]">
          <CardHeader>
            <CardTitle>{mode === "login" ? "Operator Sign In" : "Create Operator Account"}</CardTitle>
            <CardDescription>
              {mode === "login"
                ? "Authenticate to access encrypted server profiles, PTY terminals, and agent approvals."
                : "Passwords require at least 10 characters. All credentials are stored with Argon2 + AES-256-GCM."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-3.5">
              {mode === "register" ? (
                <div className="space-y-1">
                  <label htmlFor="fullName" className="text-xs font-medium text-zinc-300">
                    Full Name
                  </label>
                  <input
                    id="fullName"
                    type="text"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Alex Rivera"
                    className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
                  />
                </div>
              ) : null}

              <div className="space-y-1">
                <label htmlFor="email" className="text-xs font-medium text-zinc-300">
                  Email Address
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="operator@example.com"
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div className="space-y-1">
                <label htmlFor="password" className="text-xs font-medium text-zinc-300">
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  required
                  minLength={mode === "register" ? 10 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
                />
              </div>

              {error ? (
                <div
                  role="alert"
                  className="flex items-center gap-2 rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
                >
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              ) : null}

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {mode === "login" ? "Sign In" : "Create Account"}
              </Button>
            </form>

            <div className="mt-4 flex items-center justify-between border-t border-zinc-800 pt-3 text-xs">
              <span className="text-zinc-500">
                {mode === "login" ? "Need an operator account?" : "Already registered?"}
              </span>
              <button
                type="button"
                onClick={() => {
                  setMode(mode === "login" ? "register" : "login");
                  setError(null);
                }}
                className="font-medium text-emerald-400 hover:text-emerald-300"
              >
                {mode === "login" ? "Register" : "Sign In"}
              </button>
            </div>
          </CardContent>
        </Card>

        <div className="flex items-center justify-center gap-1.5 text-[11px] text-zinc-500">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
          <span>Strict user isolation &amp; encrypted credential vault</span>
        </div>
      </div>
    </div>
  );
}
