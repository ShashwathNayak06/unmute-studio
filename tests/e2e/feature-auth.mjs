// Browser-only shell credentials. Requires the reserved fixture.invalid issuer.
export async function fixtureLogin(page) {
  const user = {
    id: crypto.randomUUID(),
    email: "creator@example.invalid",
    role: "authenticated",
    aud: "authenticated",
    app_metadata: {},
    user_metadata: {},
  };
  await page.route("**/api/v1/me", (route) => route.fulfill({ json: user }));
  await page.route("**/api/v1/health/ready", (route) =>
    route.fulfill({ json: { status: "ready" } }),
  );
  await page.route("https://fixture.invalid/auth/v1/**", (route) =>
    route.fulfill({ json: user }),
  );
  await page.addInitScript((user) => {
    const expires_at = Math.floor(Date.now() / 1000) + 3600;
    const part = (obj) => btoa(JSON.stringify(obj)).replaceAll("=", "");
    const access_token =
      part({ alg: "ES256" }) +
      "." +
      part({ sub: user.id, exp: expires_at }) +
      ".Zml4dHVyZQ";
    localStorage.setItem(
      "sb-fixture-auth-token",
      JSON.stringify({
        access_token,
        refresh_token: "fixture",
        expires_at,
        expires_in: 3600,
        token_type: "bearer",
        user,
      }),
    );
  }, user);
}
