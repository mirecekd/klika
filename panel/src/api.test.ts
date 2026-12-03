// panel/src/api.test.ts
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiJson, setUnauthorizedHandler } from "./api";

function stubFetch(status: number, body: unknown = { error: "unauthorized", message: "no" }): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(status === 204 ? null : JSON.stringify(body), { status })),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(() => {});
});

describe("api client 401 handling", () => {
  it("calls the unauthorized handler and throws ApiError on 401", async () => {
    stubFetch(401);
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    await expect(apiJson("/v1/projects")).rejects.toMatchObject({ status: 401, code: "unauthorized" });
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("does not call the handler when handleUnauthorized is false", async () => {
    stubFetch(401);
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    await expect(apiJson("/v1/login", { method: "POST", json: { token: "x" }, handleUnauthorized: false })).rejects.toBeInstanceOf(ApiError);
    expect(handler).not.toHaveBeenCalled();
  });

  it("does not call the handler on other errors and returns undefined on 204", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    stubFetch(403, { error: "forbidden", message: "scope" });
    await expect(apiJson("/v1/remember", { json: {} })).rejects.toMatchObject({ status: 403 });
    stubFetch(204);
    await expect(apiJson("/v1/remember", { json: {} })).resolves.toBeUndefined();
    expect(handler).not.toHaveBeenCalled();
  });

  it("sends JSON body with same-origin credentials and no token in the URL", async () => {
    stubFetch(204);
    await apiJson("/v1/login", { json: { token: "abc" }, handleUnauthorized: false });
    const [url, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/v1/login");
    expect(init.credentials).toBe("same-origin");
    expect(init.method).toBe("POST");
  });
});
