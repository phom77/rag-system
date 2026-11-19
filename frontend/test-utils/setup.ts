import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, vi } from "vitest";
import { server } from "./msw/server";

export const mockRouter = {
  push: vi.fn(),
  replace: vi.fn(),
  back: vi.fn(),
  prefetch: vi.fn(),
  refresh: vi.fn(),
};

let currentPathname = "/chat";
let currentSearchParams = new URLSearchParams();

export function setMockLocation(pathname: string, search = "") {
  currentPathname = pathname;
  currentSearchParams = new URLSearchParams(search);
}

vi.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  usePathname: () => currentPathname,
  useSearchParams: () => currentSearchParams,
}));

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

if (typeof window.HTMLElement.prototype.scrollIntoView === "undefined") {
  window.HTMLElement.prototype.scrollIntoView = () => {};
}

function readBlobBytes(blob: Blob): Promise<Uint8Array> {
  if (typeof blob.arrayBuffer === "function") {
    return blob.arrayBuffer().then((buf) => new Uint8Array(buf));
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () =>
      resolve(new Uint8Array(reader.result as ArrayBuffer));
    reader.onerror = () => reject(reader.error ?? new Error("Failed reading blob"));
    reader.readAsArrayBuffer(blob);
  });
}

async function serializeJsdomFormData(
  form: FormData,
): Promise<{ contentType: string; body: Uint8Array }> {
  const boundary = `----ragTestBoundary${Math.random().toString(16).slice(2)}`;
  const encoder = new TextEncoder();
  const chunks: Uint8Array[] = [];

  for (const [key, value] of form.entries()) {
    if (typeof value === "string") {
      chunks.push(
        encoder.encode(
          `--${boundary}\r\nContent-Disposition: form-data; name="${key}"\r\n\r\n${value}\r\n`,
        ),
      );
    } else {
      const filename =
        typeof (value as File).name === "string" ? (value as File).name : "blob";
      const mimeType = value.type || "application/octet-stream";
      const fileBytes = await readBlobBytes(value);
      chunks.push(
        encoder.encode(
          `--${boundary}\r\nContent-Disposition: form-data; name="${key}"; filename="${filename}"\r\nContent-Type: ${mimeType}\r\n\r\n`,
        ),
      );
      chunks.push(fileBytes);
      chunks.push(encoder.encode("\r\n"));
    }
  }
  chunks.push(encoder.encode(`--${boundary}--\r\n`));

  const totalLength = chunks.reduce((sum, chunk) => sum + chunk.byteLength, 0);
  const body = new Uint8Array(totalLength);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }

  return {
    contentType: `multipart/form-data; boundary=${boundary}`,
    body,
  };
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: "error" });

  // jsdom's FormData/File cross-realm mismatch stalls Node undici's fetch()
  // body reader when intercepted by MSW. Serialize FormData parts cleanly in
  // test runs while keeping app fetch() behavior completely unchanged.
  const mswFetch = globalThis.fetch;
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.body instanceof FormData) {
      const { contentType, body } = await serializeJsdomFormData(init.body);
      const headers = new Headers(init.headers);
      if (!headers.has("content-type")) {
        headers.set("content-type", contentType);
      }
      return mswFetch(input, { ...init, headers, body: body as unknown as BodyInit });
    }
    return mswFetch(input, init);
  };
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  vi.clearAllMocks();
  setMockLocation("/chat", "");
});

afterAll(() => server.close());
