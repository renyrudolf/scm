import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.vue";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" }
  });
}

const item = {
  id: 1,
  sku: "A1",
  status: "pending",
  warehouse_id: 1,
  created_at: "2025-01-01T09:00:00"
};

function searchResponse(overrides: Partial<Record<string, unknown>> = {}): Record<string, unknown> {
  return {
    items: [item],
    page: 1,
    page_size: 50,
    total_items: 1,
    total_pages: 1,
    sort_by: "id",
    sort_dir: "asc",
    ...overrides
  };
}

function authorization(init?: RequestInit): string | undefined {
  const headers = init?.headers;
  if (headers instanceof Headers) {
    return headers.get("Authorization") ?? undefined;
  }
  return (headers as Record<string, string> | undefined)?.Authorization;
}

describe("App", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("shows a clear error when credentials are invalid", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ detail: "Invalid" }, 401));

    const wrapper = mount(App);
    await wrapper.get('input[name="username"]').setValue("wrong");
    await wrapper.get('input[name="password"]').setValue("wrong");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("Usuario o contrasena invalidos.");
    expect(sessionStorage.getItem("scm_access_token")).toBeNull();
  });

  it("logs in, stores the token, searches items and renders the protected table", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);

      if (url.endsWith("/auth/login")) {
        return jsonResponse({
          access_token: "access-token",
          refresh_token: "refresh-token",
          token_type: "bearer"
        });
      }

      if (url.endsWith("/auth/me")) {
        expect(init?.headers).toMatchObject({ Authorization: "Bearer access-token" });
        return jsonResponse({ username: "admin", role: "admin" });
      }

      if (url.endsWith("/items/search")) {
        expect(init?.headers).toMatchObject({ Authorization: "Bearer access-token" });
        expect(JSON.parse(String(init?.body))).toEqual({
          filters: [],
          page: 1,
          page_size: 50,
          sort_by: "id",
          sort_dir: "asc"
        });
        return jsonResponse(searchResponse());
      }

      throw new Error(`Unexpected request: ${url}`);
    });

    const wrapper = mount(App);
    await wrapper.get('input[name="username"]').setValue("admin");
    await wrapper.get('input[name="password"]').setValue("admin");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(sessionStorage.getItem("scm_access_token")).toBe("access-token");
    expect(sessionStorage.getItem("scm_refresh_token")).toBe("refresh-token");
    expect(wrapper.text()).toContain("Cerrar sesion");
    expect(wrapper.text()).toContain("A1");
    expect(wrapper.text()).toContain("pending");
  });

  it("sends the selected filters, pagination and sorting in the search request", async () => {
    sessionStorage.setItem("scm_access_token", "saved-token");
    sessionStorage.setItem("scm_refresh_token", "saved-refresh-token");
    const searchBodies: unknown[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);

      if (url.endsWith("/auth/me")) {
        return jsonResponse({ username: "demo", role: "user" });
      }

      if (url.endsWith("/items/search")) {
        searchBodies.push(JSON.parse(String(init?.body)));
        return jsonResponse(searchResponse({ items: [] }));
      }

      throw new Error(`Unexpected request: ${url}`);
    });

    const wrapper = mount(App);
    await flushPromises();

    const inputs = wrapper.findAll("input");
    await inputs[0].setValue("pending");
    await inputs[1].setValue("1");
    await inputs[2].setValue("A");
    await inputs[3].setValue(25);
    await wrapper.find("select").setValue("created_at");
    await wrapper.get("button.search-button").trigger("click");
    await flushPromises();

    expect(searchBodies[searchBodies.length - 1]).toEqual({
      filters: [
        { field: "status", op: "=", value: "pending" },
        { field: "warehouse_id", op: "=", value: 1 },
        { field: "sku", op: "like", value: "A%" }
      ],
      page: 1,
      page_size: 25,
      sort_by: "created_at",
      sort_dir: "asc"
    });
  });

  it("refreshes the access token and retries a protected search", async () => {
    sessionStorage.setItem("scm_access_token", "expired-token");
    sessionStorage.setItem("scm_refresh_token", "refresh-token");
    const calls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push(url);

      if (url.endsWith("/auth/me") && authorization(init) === "Bearer expired-token") {
        return jsonResponse({ detail: "Expired" }, 401);
      }

      if (url.endsWith("/auth/refresh")) {
        return jsonResponse({
          access_token: "new-access-token",
          refresh_token: "new-refresh-token",
          token_type: "bearer"
        });
      }

      if (url.endsWith("/auth/me")) {
        return jsonResponse({ username: "demo", role: "user" });
      }

      if (url.endsWith("/items/search")) {
        expect(init?.headers).toMatchObject({ Authorization: "Bearer new-access-token" });
        return jsonResponse(searchResponse());
      }

      throw new Error(`Unexpected request: ${url}`);
    });

    const wrapper = mount(App);
    await flushPromises();

    expect(calls.some((url) => url.endsWith("/auth/refresh"))).toBe(true);
    expect(sessionStorage.getItem("scm_access_token")).toBe("new-access-token");
    expect(sessionStorage.getItem("scm_refresh_token")).toBe("new-refresh-token");
    expect(wrapper.text()).toContain("A1");
  });

  it("returns to login when a protected search receives 401", async () => {
    sessionStorage.setItem("scm_access_token", "expired-token");
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ detail: "Expired" }, 401));

    const wrapper = mount(App);
    await flushPromises();

    expect(sessionStorage.getItem("scm_access_token")).toBeNull();
    expect(wrapper.text()).toContain("La sesion ha caducado. Inicia sesion de nuevo.");
    expect(wrapper.text()).toContain("WMS Items");
  });
});
