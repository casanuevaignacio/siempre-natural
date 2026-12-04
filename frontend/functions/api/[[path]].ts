interface Env {
  BACKEND_ORIGIN: string;
}

interface PagesContext {
  request: Request;
  env: Env;
}

export async function onRequest({
  request,
  env,
}: PagesContext): Promise<Response> {
  let backend: URL;
  try {
    backend = new URL(env.BACKEND_ORIGIN);
  } catch {
    return new Response("BACKEND_ORIGIN must be a valid HTTPS origin.", {
      status: 500,
    });
  }

  if (
    backend.protocol !== "https:" ||
    backend.pathname !== "/" ||
    backend.search ||
    backend.hash ||
    backend.username ||
    backend.password
  ) {
    return new Response("BACKEND_ORIGIN must be a valid HTTPS origin.", {
      status: 500,
    });
  }

  const incomingUrl = new URL(request.url);
  const target = new URL(
    `${incomingUrl.pathname}${incomingUrl.search}`,
    backend.origin,
  );
  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.delete("x-forwarded-host");
  headers.set("x-forwarded-proto", "https");

  const upstreamRequest = new Request(target, {
    method: request.method,
    headers,
    body:
      request.method === "GET" || request.method === "HEAD"
        ? undefined
        : request.body,
    redirect: "manual",
  });

  return fetch(upstreamRequest);
}
