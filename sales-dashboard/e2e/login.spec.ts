import { test, expect } from "@playwright/test";

test("login screen is accessible and offers email/password sign-in", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Вход в систему" })).toBeVisible();
  await expect(page.getByLabel("Электронная почта")).toHaveAttribute("type", "email");
  await expect(page.getByLabel("Пароль")).toHaveAttribute("type", "password");
  await expect(page.getByRole("button", { name: "Войти" })).toBeVisible();
});
