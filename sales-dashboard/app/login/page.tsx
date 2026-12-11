"use client";

import { FormEvent, useState } from "react";

export default function Login() {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    const form = new FormData(event.currentTarget);
    const response = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: String(form.get("email") || "").trim(), password: String(form.get("password") || "") }),
    });
    if (!response.ok) {
      setMessage("Не удалось войти. Проверьте адрес и пароль либо обратитесь к администратору.");
      setBusy(false);
      return;
    }
    window.location.assign("/");
  }

  return <main className="min-h-screen grid place-items-center p-6">
    <form onSubmit={submit} className="card w-full max-w-sm space-y-5 p-7">
      <div><p className="text-sm font-semibold text-sky-700">AVENUE SALES AUDIT</p><h1 className="mt-2 text-2xl font-semibold">Вход в систему</h1><p className="muted mt-1 text-sm">Используйте учётную запись Supabase Auth.</p></div>
      <label className="block text-sm">Электронная почта<input className="control mt-1 w-full" type="email" name="email" autoComplete="username" required /></label>
      <label className="block text-sm">Пароль<input className="control mt-1 w-full" type="password" name="password" autoComplete="current-password" required /></label>
      {message && <p role="alert" className="text-sm text-red-700">{message}</p>}
      <button disabled={busy} className="w-full rounded-lg bg-sky-600 px-4 py-2.5 font-medium text-white disabled:opacity-60">{busy ? "Входим…" : "Войти"}</button>
    </form>
  </main>;
}
